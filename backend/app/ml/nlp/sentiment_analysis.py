"""Sentiment analysis for financial text: VADER baseline + optional FinBERT.

The module provides a fast, deterministic, lexicon-based scorer (a VADER-style
analyzer extended with a finance-specific lexicon, negation and intensifier
handling) and an optional transformer-based scorer (FinBERT) used only for
research when the ``transformers`` package is installed. Both feed a single
:class:`SentimentScore` so downstream code never depends on which engine ran.

Design notes
------------
- **Deterministic baseline.** The lexicon scorer gives identical output for
  identical input (ML-standards reproducibility requirement). FinBERT is
  strictly optional and never required for correctness.
- **Calibration.** Helpers compute Brier score and expected calibration error
  so sentiment-derived probabilities can be checked against the
  ``< 0.1`` Brier target in the ml-standards workspace rule.
- **Point-in-time safety.** :func:`is_point_in_time_safe` enforces that a news
  item at time *t* may only inform a prediction strictly after *t*.
- **Feature versioning.** ``SENTIMENT_FEATURE_VERSION`` is bumped whenever the
  lexicon or scoring formula changes.
"""

from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from app.core.indian import now_utc
from app.core.logging import get_logger

log = get_logger("sentiment")

#: Bump when the lexicon or scoring formula changes (ml-standards versioning).
SENTIMENT_FEATURE_VERSION = "sentiment_features_v1.0"

_TOKEN_RE = re.compile(r"[a-z0-9']+")


class SentimentLabel(StrEnum):
    """Discrete sentiment bucket derived from a continuous score."""

    VERY_POSITIVE = "very_positive"  # score > 0.6
    POSITIVE = "positive"  # 0.2 < score <= 0.6
    NEUTRAL = "neutral"  # -0.2 <= score <= 0.2
    NEGATIVE = "negative"  # -0.6 <= score < -0.2
    VERY_NEGATIVE = "very_negative"  # score < -0.6


# ---------------------------------------------------------------------------
# Finance-specific lexicon. Weights are in [-1, 1]; magnitude encodes intensity.
# ---------------------------------------------------------------------------
_POSITIVE_LEXICON: dict[str, float] = {
    "gain": 0.6,
    "gains": 0.6,
    "profit": 0.6,
    "profits": 0.6,
    "surge": 0.9,
    "surges": 0.9,
    "jump": 0.7,
    "jumps": 0.7,
    "rise": 0.5,
    "rises": 0.5,
    "rally": 0.8,
    "rallies": 0.8,
    "upside": 0.6,
    "growth": 0.6,
    "strong": 0.6,
    "beat": 0.7,
    "beats": 0.7,
    "exceed": 0.7,
    "exceeds": 0.7,
    "outperform": 0.8,
    "upgrade": 0.8,
    "upgraded": 0.8,
    "record": 0.6,
    "bullish": 0.8,
    "recovery": 0.6,
    "dividend": 0.3,
    "expansion": 0.5,
}

_NEGATIVE_LEXICON: dict[str, float] = {
    "loss": -0.6,
    "losses": -0.6,
    "plunge": -0.9,
    "plunges": -0.9,
    "crash": -0.95,
    "fall": -0.5,
    "falls": -0.5,
    "decline": -0.6,
    "declines": -0.6,
    "weak": -0.6,
    "miss": -0.7,
    "misses": -0.7,
    "downside": -0.6,
    "downgrade": -0.8,
    "downgraded": -0.8,
    "underperform": -0.8,
    "bearish": -0.8,
    "fraud": -0.95,
    "probe": -0.7,
    "penalty": -0.7,
    "default": -0.85,
    "lawsuit": -0.6,
    "litigation": -0.6,
    "concern": -0.5,
    "uncertainty": -0.5,
    "disappointing": -0.7,
    "selloff": -0.8,
    "sell-off": -0.8,
}

#: Words that negate the following sentiment term within a short window.
_NEGATORS: frozenset[str] = frozenset({"not", "no", "never", "without", "fails", "fail", "failed", "cannot"})

#: Multiplicative intensity boosters applied to the next sentiment term.
_INTENSIFIERS: dict[str, float] = {
    "very": 1.3,
    "significantly": 1.3,
    "sharply": 1.4,
    "massive": 1.5,
    "huge": 1.4,
    "slightly": 0.6,
    "marginally": 0.6,
    "modest": 0.7,
}


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def score_to_label(score: float) -> SentimentLabel:
    """Map a continuous ``[-1, 1]`` score to a :class:`SentimentLabel`."""
    if score > 0.6:
        return SentimentLabel.VERY_POSITIVE
    if score > 0.2:
        return SentimentLabel.POSITIVE
    if score >= -0.2:
        return SentimentLabel.NEUTRAL
    if score >= -0.6:
        return SentimentLabel.NEGATIVE
    return SentimentLabel.VERY_NEGATIVE


@dataclass
class SentimentScore:
    """Complete, immutable-after-construction sentiment result for one text."""

    text: str
    vader_score: float
    vader_confidence: float
    finbert_score: float | None = None
    finbert_confidence: float | None = None
    ensemble_score: float = 0.0
    ensemble_confidence: float = 0.0
    label: SentimentLabel = SentimentLabel.NEUTRAL
    calculated_at: datetime = field(default_factory=now_utc)
    model_versions: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Confidence-weighted ensemble of whichever engines produced a score.
        scores: list[float] = [self.vader_score]
        weights: list[float] = [max(self.vader_confidence, 1e-6)]
        if self.finbert_score is not None and self.finbert_confidence is not None:
            scores.append(self.finbert_score)
            weights.append(max(self.finbert_confidence, 1e-6))
        total_weight = sum(weights)
        self.ensemble_score = round(sum(s * w for s, w in zip(scores, weights, strict=True)) / total_weight, 4)
        self.ensemble_confidence = round(sum(weights) / len(weights), 4)
        self.label = score_to_label(self.ensemble_score)
        self.model_versions.setdefault("lexicon", SENTIMENT_FEATURE_VERSION)

    def to_probability(self) -> float:
        """Map the ensemble score to a calibrated ``P(up)`` in ``[0, 1]``.

        Uses a logistic squashing of the score so that a neutral score maps to
        ``0.5`` and the extremes approach (but never reach) 0 and 1.
        """
        return round(1.0 / (1.0 + math.exp(-2.5 * self.ensemble_score)), 4)


class VADERSentimentAnalyzer:
    """Deterministic lexicon-based scorer tuned for financial headlines.

    Extends a bag-of-words lexicon with negation and intensifier handling. It is
    fast, explainable and reproducible, making it the baseline engine.
    """

    def __init__(self) -> None:
        self._positive = _POSITIVE_LEXICON
        self._negative = _NEGATIVE_LEXICON

    def score(self, text: str) -> tuple[float, float]:
        """Return ``(score, confidence)`` for ``text``.

        ``score`` is in ``[-1, 1]``; ``confidence`` in ``[0, 1]`` grows with the
        number of sentiment-bearing tokens found.
        """
        tokens = _tokenize(text)
        if not tokens:
            return 0.0, 0.0

        contributions: list[float] = []
        for index, token in enumerate(tokens):
            weight = self._positive.get(token, self._negative.get(token))
            if weight is None:
                continue
            multiplier = 1.0
            negated = False
            # Look back up to two tokens for negators / intensifiers.
            for back in (1, 2):
                if index - back < 0:
                    break
                prev = tokens[index - back]
                if prev in _NEGATORS:
                    negated = True
                if prev in _INTENSIFIERS:
                    multiplier *= _INTENSIFIERS[prev]
            value = weight * multiplier
            if negated:
                value = -value * 0.8
            contributions.append(max(-1.0, min(1.0, value)))

        if not contributions:
            return 0.0, 0.0

        raw = sum(contributions) / math.sqrt(len(contributions))
        score = max(-1.0, min(1.0, raw))
        confidence = min(1.0, 0.2 + 0.15 * len(contributions))
        return round(score, 4), round(confidence, 4)

    def analyze(self, text: str) -> SentimentScore:
        """Produce a :class:`SentimentScore` from the lexicon engine alone."""
        score, confidence = self.score(text)
        return SentimentScore(text=text, vader_score=score, vader_confidence=confidence)


class FinBERTSentimentAnalyzer:
    """Optional transformer scorer (ProsusAI/finbert).

    Degrades gracefully: if ``transformers`` is not installed or the model
    cannot be loaded, :attr:`available` is ``False`` and :meth:`score` returns
    ``None`` so callers fall back to the lexicon baseline.
    """

    def __init__(self, *, lazy: bool = True) -> None:
        self.available = False
        self._pipeline: Any = None
        if not lazy:
            self._load()

    def _load(self) -> None:
        try:
            from transformers import pipeline

            self._pipeline = pipeline("sentiment-analysis", model="ProsusAI/finbert")
            self.available = True
            log.info("finbert_loaded")
        except Exception as exc:  # pragma: no cover - optional dependency path
            log.warning("finbert_unavailable", error=str(exc))
            self.available = False

    def score(self, text: str) -> tuple[float, float] | None:
        """Return ``(score, confidence)`` or ``None`` when unavailable."""
        if self._pipeline is None and not self.available:
            self._load()
        if not self.available or self._pipeline is None:
            return None
        try:  # pragma: no cover - requires the optional model
            result = self._pipeline(text[:512])
            top = result[0]
            label = str(top["label"]).lower()
            probability = float(top["score"])
            if label == "positive":
                return probability, probability
            if label == "negative":
                return -probability, probability
            return 0.0, probability
        except Exception as exc:  # pragma: no cover
            log.error("finbert_failed", error=str(exc))
            return None


class SentimentCache:
    """In-memory sentiment cache with a staleness window.

    Keyed on the text content so repeated scoring of identical headlines is
    free. Entries older than :attr:`ttl` are treated as stale and recomputed,
    which keeps cached values from silently drifting out of date.
    """

    def __init__(self, ttl: timedelta = timedelta(hours=6)) -> None:
        self.ttl = ttl
        self._store: dict[str, SentimentScore] = {}

    @staticmethod
    def _key(text: str) -> str:
        return str(hash(text))

    def get(self, text: str, *, now: datetime | None = None) -> SentimentScore | None:
        """Return a fresh cached score, or ``None`` if missing/stale."""
        entry = self._store.get(self._key(text))
        if entry is None:
            return None
        reference = now or now_utc()
        if reference - entry.calculated_at > self.ttl:
            return None
        return entry

    def put(self, score: SentimentScore) -> None:
        self._store[self._key(score.text)] = score

    def is_stale(self, text: str, *, now: datetime | None = None) -> bool:
        """Whether a cached entry exists but has exceeded its TTL."""
        entry = self._store.get(self._key(text))
        if entry is None:
            return True
        reference = now or now_utc()
        return reference - entry.calculated_at > self.ttl


class SentimentAnalyzer:
    """Facade combining the lexicon baseline with the optional FinBERT engine."""

    def __init__(self, *, use_finbert: bool = False, cache: SentimentCache | None = None) -> None:
        self.vader = VADERSentimentAnalyzer()
        self.finbert = FinBERTSentimentAnalyzer() if use_finbert else None
        self.cache = cache or SentimentCache()

    def analyze(self, text: str, *, use_cache: bool = True) -> SentimentScore:
        """Score ``text`` with every available engine and cache the result."""
        if use_cache:
            cached = self.cache.get(text)
            if cached is not None:
                return cached

        vader_score, vader_confidence = self.vader.score(text)
        finbert_score: float | None = None
        finbert_confidence: float | None = None
        if self.finbert is not None:
            finbert = self.finbert.score(text)
            if finbert is not None:
                finbert_score, finbert_confidence = finbert

        result = SentimentScore(
            text=text,
            vader_score=vader_score,
            vader_confidence=vader_confidence,
            finbert_score=finbert_score,
            finbert_confidence=finbert_confidence,
        )
        self.cache.put(result)
        return result

    def batch_analyze(self, texts: list[str]) -> list[SentimentScore]:
        """Score a list of texts (order preserved)."""
        return [self.analyze(text) for text in texts]

    def analyze_news_article(self, title: str, content: str) -> SentimentScore:
        """Score an article, weighting the headline over the body."""
        combined = f"{title}. {title}. {content}"
        return self.analyze(combined, use_cache=False)


@dataclass(frozen=True)
class AggregatedSentiment:
    """Confidence-weighted aggregate across many :class:`SentimentScore`."""

    mean_score: float
    weighted_score: float
    score_std: float
    count: int
    positive_ratio: float
    negative_ratio: float


def aggregate_sentiment(scores: list[SentimentScore]) -> AggregatedSentiment:
    """Aggregate a list of scores into a single signal.

    The weighted score weights each item by its ensemble confidence, so
    low-confidence readings contribute less. Raises ``ValueError`` on an empty
    input rather than silently returning a neutral value.
    """
    if not scores:
        raise ValueError("aggregate_sentiment requires at least one score")
    values = [s.ensemble_score for s in scores]
    weights = [max(s.ensemble_confidence, 1e-6) for s in scores]
    mean_score = statistics.fmean(values)
    weighted_score = sum(v * w for v, w in zip(values, weights, strict=True)) / sum(weights)
    score_std = statistics.pstdev(values) if len(values) > 1 else 0.0
    positive = sum(1 for v in values if v > 0.2)
    negative = sum(1 for v in values if v < -0.2)
    return AggregatedSentiment(
        mean_score=round(mean_score, 4),
        weighted_score=round(weighted_score, 4),
        score_std=round(score_std, 4),
        count=len(values),
        positive_ratio=round(positive / len(values), 4),
        negative_ratio=round(negative / len(values), 4),
    )


# ---------------------------------------------------------------------------
# Point-in-time safety
# ---------------------------------------------------------------------------
def is_point_in_time_safe(news_time: datetime, prediction_time: datetime) -> bool:
    """Return ``True`` iff ``news_time`` strictly precedes ``prediction_time``.

    News published at or after the prediction instant would leak future
    information, so the comparison is strict (minimum of *t + 1*).
    """
    return news_time < prediction_time


def filter_point_in_time(
    items: list[tuple[datetime, SentimentScore]],
    prediction_time: datetime,
) -> list[SentimentScore]:
    """Keep only ``(timestamp, score)`` pairs that predate ``prediction_time``."""
    return [score for ts, score in items if is_point_in_time_safe(ts, prediction_time)]


# ---------------------------------------------------------------------------
# Calibration metrics (ml-standards rule)
# ---------------------------------------------------------------------------
def brier_score(probabilities: list[float], outcomes: list[int]) -> float:
    """Mean squared error between predicted probabilities and binary outcomes.

    Args:
        probabilities: Predicted ``P(positive)`` values in ``[0, 1]``.
        outcomes: Realised binary outcomes (``0`` or ``1``).

    Returns:
        The Brier score; ``< 0.1`` is "well calibrated" per the workspace rule.
    """
    if len(probabilities) != len(outcomes):
        raise ValueError("probabilities and outcomes must be the same length")
    if not probabilities:
        raise ValueError("brier_score requires at least one observation")
    return round(
        statistics.fmean((p - o) ** 2 for p, o in zip(probabilities, outcomes, strict=True)),
        6,
    )


def expected_calibration_error(
    probabilities: list[float],
    outcomes: list[int],
    *,
    bins: int = 10,
) -> float:
    """Expected calibration error (ECE) across ``bins`` probability buckets."""
    if len(probabilities) != len(outcomes):
        raise ValueError("probabilities and outcomes must be the same length")
    if not probabilities:
        raise ValueError("expected_calibration_error requires at least one observation")
    total = len(probabilities)
    error = 0.0
    for b in range(bins):
        lo = b / bins
        hi = (b + 1) / bins
        members = [
            (p, o)
            for p, o in zip(probabilities, outcomes, strict=True)
            if (lo <= p < hi) or (b == bins - 1 and p == hi)
        ]
        if not members:
            continue
        avg_conf = statistics.fmean(p for p, _ in members)
        avg_acc = statistics.fmean(o for _, o in members)
        error += (len(members) / total) * abs(avg_conf - avg_acc)
    return round(error, 6)


# ---------------------------------------------------------------------------
# Baselines (ml-standards: always compare against a trivial baseline)
# ---------------------------------------------------------------------------
def mean_sentiment_baseline(scores: list[SentimentScore]) -> float:
    """Baseline predictor: the mean ensemble sentiment over the window."""
    if not scores:
        return 0.0
    return round(statistics.fmean(s.ensemble_score for s in scores), 4)


def random_classifier_probability() -> float:
    """Baseline classifier probability (no information): always ``0.5``."""
    return 0.5


# ---------------------------------------------------------------------------
# Convenience helpers retained for API compatibility
# ---------------------------------------------------------------------------
def classify_sentiment_intensity(score: float) -> str:
    """Classify the magnitude of a sentiment score into a coarse band."""
    magnitude = abs(score)
    if magnitude > 0.9:
        return "extreme"
    if magnitude > 0.7:
        return "strong"
    if magnitude > 0.5:
        return "moderate"
    if magnitude > 0.2:
        return "weak"
    return "negligible"


def sentiment_to_direction(score: float) -> str:
    """Convert a sentiment score to a market direction label."""
    if score > 0.2:
        return "bullish"
    if score < -0.2:
        return "bearish"
    return "neutral"
