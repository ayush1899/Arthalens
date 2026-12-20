"""Attribute price movements to news sentiment and events.

Measures the relationship between news sentiment and subsequent price moves,
attributes a move to candidate factors, groups related events in time, and
validates the sentiment→return relationship with a *walk-forward* scheme so no
future information leaks into any fold (ml-standards rule).

All statistics are implemented in pure Python for determinism and so the module
carries no hard dependency on SciPy at import time.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from app.core.indian import now_utc
from app.core.logging import get_logger

log = get_logger("market_impact")

IMPACT_MODEL_VERSION = "market_impact_v1.0"


class ImpactSeverity(StrEnum):
    """Coarse band describing the magnitude of a price reaction."""

    NEGLIGIBLE = "negligible"  # |move| < 0.5%
    MINOR = "minor"  # 0.5% - 2%
    MODERATE = "moderate"  # 2% - 5%
    MAJOR = "major"  # 5% - 10%
    EXTREME = "extreme"  # > 10%


def classify_severity(price_change_pct: float) -> ImpactSeverity:
    """Classify an absolute percentage move into an :class:`ImpactSeverity`."""
    magnitude = abs(price_change_pct)
    if magnitude < 0.5:
        return ImpactSeverity.NEGLIGIBLE
    if magnitude < 2.0:
        return ImpactSeverity.MINOR
    if magnitude < 5.0:
        return ImpactSeverity.MODERATE
    if magnitude < 10.0:
        return ImpactSeverity.MAJOR
    return ImpactSeverity.EXTREME


@dataclass
class MarketReaction:
    """A measured price reaction attributed to a sentiment-bearing event."""

    event_id: str
    symbol: str
    sentiment_score: float
    event_type: str
    price_before: float
    price_after: float
    price_change_pct: float
    event_time: datetime
    reaction_window_minutes: int = 60
    attributed_impact: float = 0.0
    confidence: float = 0.5
    severity: ImpactSeverity = ImpactSeverity.NEGLIGIBLE


@dataclass
class AnomalyDetection:
    """An event whose realised reaction diverged sharply from its peers."""

    symbol: str
    event_id: str
    expected_direction: str
    actual_direction: str
    expected_magnitude: float
    actual_magnitude: float
    anomaly_score: float
    possible_explanations: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class WalkForwardResult:
    """Outcome of a walk-forward evaluation of the sentiment→return model."""

    fold_accuracies: list[float]
    mean_accuracy: float
    baseline_accuracy: float
    beats_baseline: bool
    sample_count: int


# ---------------------------------------------------------------------------
# Statistics helpers (pure Python, deterministic)
# ---------------------------------------------------------------------------
def pearson_correlation(xs: list[float], ys: list[float]) -> float:
    """Pearson correlation coefficient; ``0.0`` when undefined."""
    if len(xs) != len(ys):
        raise ValueError("series must be the same length")
    if len(xs) < 2:
        return 0.0
    mean_x = statistics.fmean(xs)
    mean_y = statistics.fmean(ys)
    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True))
    var_x = sum((x - mean_x) ** 2 for x in xs)
    var_y = sum((y - mean_y) ** 2 for y in ys)
    if var_x <= 0.0 or var_y <= 0.0:
        return 0.0
    return max(-1.0, min(1.0, cov / math.sqrt(var_x * var_y)))


def _normal_sf(z: float) -> float:
    """Survival function of the standard normal distribution."""
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def correlation_p_value(correlation: float, n: int) -> float:
    """Two-sided p-value for a correlation via a normal approximation to ``t``.

    The approximation is adequate for the sample sizes used here and avoids a
    SciPy dependency; it is intentionally conservative for very small ``n``.
    """
    if n < 3 or abs(correlation) >= 1.0:
        return 1.0 if n < 3 else 0.0
    t_stat = correlation * math.sqrt((n - 2) / max(1e-12, 1.0 - correlation**2))
    return round(2.0 * _normal_sf(abs(t_stat)), 6)


def information_coefficient(predictions: list[float], outcomes: list[float]) -> float:
    """Kendall-tau style rank agreement between predictions and outcomes."""
    if len(predictions) != len(outcomes):
        raise ValueError("series must be the same length")
    n = len(predictions)
    if n < 2:
        return 0.0
    concordant = 0
    discordant = 0
    for i in range(n):
        for j in range(i + 1, n):
            product = (predictions[i] - predictions[j]) * (outcomes[i] - outcomes[j])
            if product > 0:
                concordant += 1
            elif product < 0:
                discordant += 1
    total = concordant + discordant
    if total == 0:
        return 0.0
    return round((concordant - discordant) / total, 4)


# ---------------------------------------------------------------------------
# Analyzer
# ---------------------------------------------------------------------------
_EVENT_MULTIPLIERS: dict[str, float] = {
    "earnings": 2.0,
    "acquisition": 2.5,
    "merger": 3.0,
    "product_launch": 1.5,
    "crisis": 2.0,
    "regulatory": 1.8,
    "credit_rating": 1.6,
}


class MarketImpactAnalyzer:
    """Attribute and validate the market impact of sentiment-bearing events."""

    def __init__(self) -> None:
        self.reactions: list[MarketReaction] = []
        self.anomalies: list[AnomalyDetection] = []

    def analyze_event_impact(
        self,
        *,
        event_id: str,
        symbol: str,
        sentiment_score: float,
        event_type: str,
        prices_before: list[float],
        prices_after: list[float],
        event_time: datetime | None = None,
        reaction_window_minutes: int = 60,
    ) -> MarketReaction:
        """Measure the price reaction to an event and attribute an expected move.

        ``prices_before`` must be observed strictly before the event and
        ``prices_after`` strictly after, so the measurement is point-in-time
        safe by construction.
        """
        if not prices_before or not prices_after:
            raise ValueError("prices_before and prices_after must both be non-empty")

        price_before = statistics.fmean(prices_before)
        price_after = statistics.fmean(prices_after)
        price_change_pct = ((price_after - price_before) / price_before * 100.0) if price_before > 0 else 0.0

        multiplier = _EVENT_MULTIPLIERS.get(event_type, 1.0)
        expected_impact_pct = sentiment_score * multiplier
        confidence = min(1.0, abs(price_change_pct) / (abs(expected_impact_pct) + 0.1))

        reaction = MarketReaction(
            event_id=event_id,
            symbol=symbol,
            sentiment_score=sentiment_score,
            event_type=event_type,
            price_before=round(price_before, 4),
            price_after=round(price_after, 4),
            price_change_pct=round(price_change_pct, 4),
            event_time=event_time or now_utc(),
            reaction_window_minutes=reaction_window_minutes,
            attributed_impact=round(expected_impact_pct, 4),
            confidence=round(confidence, 4),
            severity=classify_severity(price_change_pct),
        )
        self.reactions.append(reaction)
        log.info(
            "event_impact",
            symbol=symbol,
            event_type=event_type,
            sentiment=round(sentiment_score, 3),
            price_change_pct=reaction.price_change_pct,
            severity=reaction.severity.value,
        )
        return reaction

    def calculate_correlation(
        self,
        sentiment_scores: list[float],
        price_changes: list[float],
    ) -> tuple[float, float]:
        """Return ``(correlation, p_value)`` between sentiment and price change."""
        correlation = pearson_correlation(sentiment_scores, price_changes)
        p_value = correlation_p_value(correlation, len(sentiment_scores))
        log.info("sentiment_price_correlation", correlation=round(correlation, 3), p_value=p_value)
        return correlation, p_value

    def detect_anomalies(
        self,
        reactions: list[MarketReaction],
        *,
        z_threshold: float = 2.0,
    ) -> list[AnomalyDetection]:
        """Flag reactions that are outliers within their own event type."""
        anomalies: list[AnomalyDetection] = []
        by_type: dict[str, list[MarketReaction]] = {}
        for reaction in reactions:
            by_type.setdefault(reaction.event_type, []).append(reaction)

        for event_reactions in by_type.values():
            if len(event_reactions) < 3:
                continue
            changes = [r.price_change_pct for r in event_reactions]
            mean_change = statistics.fmean(changes)
            std_change = statistics.pstdev(changes)
            if std_change <= 0.0:
                continue
            for reaction in event_reactions:
                z_score = abs((reaction.price_change_pct - mean_change) / std_change)
                if z_score <= z_threshold:
                    continue
                expected = _direction(reaction.sentiment_score)
                actual = _direction(reaction.price_change_pct)
                anomaly = AnomalyDetection(
                    symbol=reaction.symbol,
                    event_id=reaction.event_id,
                    expected_direction=expected,
                    actual_direction=actual,
                    expected_magnitude=round(mean_change, 4),
                    actual_magnitude=reaction.price_change_pct,
                    anomaly_score=round(min(1.0, z_score / 5.0), 4),
                    possible_explanations=_explanations(reaction, expected, actual),
                )
                anomalies.append(anomaly)
        self.anomalies.extend(anomalies)
        return anomalies

    def temporal_clusters(
        self,
        reactions: list[MarketReaction],
        *,
        window: timedelta = timedelta(hours=24),
    ) -> list[list[MarketReaction]]:
        """Group reactions whose event times fall within ``window`` of each other."""
        if not reactions:
            return []
        ordered = sorted(reactions, key=lambda r: r.event_time)
        clusters: list[list[MarketReaction]] = [[ordered[0]]]
        for reaction in ordered[1:]:
            last = clusters[-1][-1]
            if reaction.event_time - last.event_time <= window:
                clusters[-1].append(reaction)
            else:
                clusters.append([reaction])
        return clusters

    def walk_forward_validate(
        self,
        samples: list[tuple[datetime, float, float]],
        *,
        folds: int = 4,
    ) -> WalkForwardResult:
        """Walk-forward test that sentiment predicts the sign of forward return.

        Args:
            samples: ``(event_time, sentiment_score, forward_return)`` tuples.
            folds: Number of expanding-window folds.

        Returns:
            A :class:`WalkForwardResult` comparing directional accuracy to a
            majority-class baseline. Each fold trains only on data that strictly
            predates its test window, so there is no look-ahead bias.
        """
        if len(samples) < folds + 1:
            raise ValueError("not enough samples for the requested number of folds")
        ordered = sorted(samples, key=lambda s: s[0])
        n = len(ordered)
        fold_size = n // (folds + 1)

        fold_accuracies: list[float] = []
        baseline_hits = 0
        baseline_total = 0
        for fold in range(1, folds + 1):
            train_end = fold * fold_size
            test_start = train_end
            test_end = n if fold == folds else train_end + fold_size
            train = ordered[:train_end]
            test = ordered[test_start:test_end]
            if not train or not test:
                continue
            # Majority direction of forward returns in the training window.
            ups = sum(1 for _, _, ret in train if ret > 0)
            majority_up = ups >= (len(train) - ups)
            hits = 0
            for _, sentiment, forward_return in test:
                predicted_up = sentiment > 0
                actual_up = forward_return > 0
                if predicted_up == actual_up:
                    hits += 1
                # Baseline predicts the training-majority direction every time.
                if majority_up == actual_up:
                    baseline_hits += 1
                baseline_total += 1
            fold_accuracies.append(round(hits / len(test), 4))

        mean_accuracy = round(statistics.fmean(fold_accuracies), 4) if fold_accuracies else 0.0
        baseline_accuracy = round(baseline_hits / baseline_total, 4) if baseline_total else 0.0
        return WalkForwardResult(
            fold_accuracies=fold_accuracies,
            mean_accuracy=mean_accuracy,
            baseline_accuracy=baseline_accuracy,
            beats_baseline=mean_accuracy > baseline_accuracy,
            sample_count=n,
        )


def _direction(value: float) -> str:
    if value > 0:
        return "up"
    if value < 0:
        return "down"
    return "neutral"


def _explanations(reaction: MarketReaction, expected: str, actual: str) -> list[str]:
    explanations: list[str] = []
    if expected != actual:
        explanations.append("Price moved opposite to sentiment direction")
    if abs(reaction.price_change_pct) > abs(reaction.attributed_impact) * 2:
        explanations.append("Price moved far more than the attributed impact")
    elif abs(reaction.price_change_pct) < abs(reaction.attributed_impact) * 0.5:
        explanations.append("Market underreacted relative to the attributed impact")
    explanations.append("Possible overlapping news or sector-wide movement")
    return explanations[:3]


class AttributionModel:
    """Decompose a realised return into named factor contributions."""

    def attribute_price_movement(
        self,
        *,
        total_return: float,
        sentiment_contribution: float,
        technical_contribution: float,
        market_contribution: float,
    ) -> dict[str, float]:
        """Return normalised factor shares plus the unexplained residual.

        Shares are expressed as fractions of the total absolute contribution so
        they sum (with the residual) to ``1.0``.
        """
        total_contrib = abs(sentiment_contribution) + abs(technical_contribution) + abs(market_contribution)
        if total_contrib > 0:
            sentiment_pct = sentiment_contribution / total_contrib
            technical_pct = technical_contribution / total_contrib
            market_pct = market_contribution / total_contrib
        else:
            sentiment_pct = technical_pct = market_pct = 0.0
        explained = abs(sentiment_pct) + abs(technical_pct) + abs(market_pct)
        residual = max(0.0, 1.0 - explained)
        return {
            "total_return": round(total_return, 4),
            "sentiment_factor": round(sentiment_pct, 4),
            "technical_factor": round(technical_pct, 4),
            "market_factor": round(market_pct, 4),
            "residual": round(residual, 4),
        }
