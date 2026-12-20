"""Point-in-time-safe feature engineering from OHLCV bars."""

from __future__ import annotations

import math
from dataclasses import dataclass

FEATURE_NAMES = [
    "ret_1",
    "ret_5",
    "ret_10",
    "sma_gap",
    "volatility_20",
    "rsi_14",
    "volume_ratio",
    "momentum_20",
]


@dataclass
class FeatureMatrix:
    dates: list
    rows: list[list[float]]  # each row aligned with FEATURE_NAMES
    closes: list[float]
    feature_names: list[str]


def _sma(values: list[float], window: int, end: int) -> float | None:
    if end + 1 < window:
        return None
    seg = values[end + 1 - window : end + 1]
    return sum(seg) / window


def _rsi(closes: list[float], end: int, period: int = 14) -> float | None:
    if end < period:
        return None
    gains, losses = 0.0, 0.0
    for i in range(end - period + 1, end + 1):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses -= diff
    avg_gain = gains / period
    avg_loss = losses / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def build_features(bars: list[dict]) -> FeatureMatrix:
    """Build a feature matrix. Row t uses only bars[0..t] (point-in-time safe)."""
    closes = [float(b["close"]) for b in bars]
    volumes = [float(b.get("volume", 0)) for b in bars]
    dates = [b["bar_date"] for b in bars]

    rows: list[list[float]] = []
    out_dates = []
    out_closes = []
    for t in range(len(bars)):
        # require enough history for the longest lookback (20)
        if t < 20:
            continue
        ret_1 = math.log(closes[t] / closes[t - 1]) if closes[t - 1] else 0.0
        ret_5 = math.log(closes[t] / closes[t - 5]) if closes[t - 5] else 0.0
        ret_10 = math.log(closes[t] / closes[t - 10]) if closes[t - 10] else 0.0
        sma5 = _sma(closes, 5, t) or closes[t]
        sma20 = _sma(closes, 20, t) or closes[t]
        sma_gap = (sma5 - sma20) / sma20 if sma20 else 0.0
        rets_20 = [math.log(closes[i] / closes[i - 1]) for i in range(t - 19, t + 1) if closes[i - 1]]
        vol_20 = (sum((r) ** 2 for r in rets_20) / len(rets_20)) ** 0.5 if rets_20 else 0.0
        rsi = (_rsi(closes, t) or 50.0) / 100.0
        avg_vol = _sma(volumes, 20, t) or (volumes[t] or 1.0)
        volume_ratio = (volumes[t] / avg_vol) if avg_vol else 1.0
        momentum_20 = (closes[t] / closes[t - 20] - 1.0) if closes[t - 20] else 0.0

        rows.append([ret_1, ret_5, ret_10, sma_gap, vol_20, rsi, volume_ratio, momentum_20])
        out_dates.append(dates[t])
        out_closes.append(closes[t])

    return FeatureMatrix(dates=out_dates, rows=rows, closes=out_closes, feature_names=list(FEATURE_NAMES))


def make_labels(closes: list[float], horizon: int, neutral_band: float) -> list[int | None]:
    """Label per row: 1 up, 0 down, 2 neutral. None when future is unavailable.

    ``neutral`` means |forward return| <= neutral_band. Defined precisely so the
    probability of 'neutral' has an exact meaning.
    """
    labels: list[int | None] = []
    for t in range(len(closes)):
        fwd = t + horizon
        if fwd >= len(closes):
            labels.append(None)
            continue
        r = closes[fwd] / closes[t] - 1.0
        if abs(r) <= neutral_band:
            labels.append(2)
        elif r > 0:
            labels.append(1)
        else:
            labels.append(0)
    return labels


def make_open_gap_labels(opens: list[float], closes: list[float], neutral_band: float = 0.001) -> list[int | None]:
    """Classify the next session's opening gap against today's close.

    Both inputs must align with the feature rows. The final row is unlabeled
    because its next-session open is not yet known.
    """
    if len(opens) != len(closes):
        raise ValueError("open and close series must have the same length")
    labels: list[int | None] = []
    for index, close in enumerate(closes):
        if index + 1 >= len(opens) or close <= 0:
            labels.append(None)
            continue
        gap = opens[index + 1] / close - 1.0
        if abs(gap) <= neutral_band:
            labels.append(2)
        elif gap > 0:
            labels.append(1)
        else:
            labels.append(0)
    return labels
