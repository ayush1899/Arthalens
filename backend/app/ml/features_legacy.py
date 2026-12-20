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
    "ret_21",
    "ret_63",
    "ret_126",
    "ret_252",
    "range_pct",
    "close_location",
    "gap_pct",
    "volatility_5",
    "volatility_60",
    "volume_z20",
    "dollar_volume_log",
    "sma20_gap",
    "sma50_gap",
    "sma200_gap",
    "rsi_7",
    "rsi_21",
    "atr_pct",
    "drawdown_63",
    "high_52w_gap",
    "low_52w_gap",
    "weekday_sin",
    "weekday_cos",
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
        return 100.0 if avg_gain else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def build_features(bars: list[dict]) -> FeatureMatrix:
    """Build a feature matrix. Row t uses only bars[0..t] (point-in-time safe)."""
    closes = [float(b["close"]) for b in bars]
    volumes = [float(b.get("volume", 0)) for b in bars]
    highs = [float(b.get("high", b["close"])) for b in bars]
    lows = [float(b.get("low", b["close"])) for b in bars]
    opens = [float(b.get("open", b["close"])) for b in bars]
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
        rsi = _rsi(closes, t) / 100.0
        avg_vol = _sma(volumes, 20, t) or (volumes[t] or 1.0)
        volume_ratio = (volumes[t] / avg_vol) if avg_vol else 1.0
        momentum_20 = (closes[t] / closes[t - 20] - 1.0) if closes[t - 20] else 0.0
        def total_return(window: int) -> float:
            base = closes[max(0, t - window)]
            return closes[t] / base - 1.0 if base else 0.0

        rets = [math.log(closes[i] / closes[i - 1]) for i in range(max(1, t - 59), t + 1) if closes[i - 1] > 0]
        vol5 = math.sqrt(sum(x*x for x in rets[-5:]) / max(1, len(rets[-5:])))
        vol60 = math.sqrt(sum(x*x for x in rets) / max(1, len(rets)))
        vol_window = volumes[max(0, t - 19):t + 1]
        avg_v = sum(vol_window) / len(vol_window) if vol_window else 0
        std_v = math.sqrt(sum((v - avg_v) ** 2 for v in vol_window) / len(vol_window)) if vol_window else 0
        prior_vol_window = volumes[max(0, t - 20):t]
        prior_avg = sum(prior_vol_window) / len(prior_vol_window) if prior_vol_window else 0.0
        prior_std = math.sqrt(sum((v-prior_avg)**2 for v in prior_vol_window) / len(prior_vol_window)) if prior_vol_window else 0.0
        volume_z = (volumes[t] - prior_avg) / prior_std if prior_std else 0.0
        sma50 = _sma(closes, 50, t) or closes[t]
        sma200 = _sma(closes, 200, t) or closes[t]
        rsi7 = _rsi(closes, t, 7) / 100
        rsi21 = (_rsi(closes, t, 21) if t >= 21 else 50) / 100
        true_ranges = [max(highs[i]-lows[i], abs(highs[i]-closes[i-1]), abs(lows[i]-closes[i-1]))
                       for i in range(max(1, t-13), t+1)]
        atr_pct = (sum(true_ranges)/len(true_ranges))/closes[t] if true_ranges and closes[t] else 0
        peak63 = max(closes[max(0, t-62):t+1])
        maxhigh = max(highs[max(0, t-251):t+1])
        minlow = min(lows[max(0, t-251):t+1])
        weekday = dates[t].weekday() if hasattr(dates[t], "weekday") else 0
        extra = [total_return(21), total_return(63), total_return(126), total_return(252),
                 (highs[t]-lows[t])/closes[t] if closes[t] else 0,
                 ((closes[t]-lows[t])/(highs[t]-lows[t])) if highs[t] > lows[t] else .5,
                 opens[t]/closes[t-1]-1 if t and closes[t-1] else 0,
                 vol5, vol60, volume_z, math.log1p(max(0, closes[t]*volumes[t])),
                 closes[t]/sma20-1 if sma20 else 0, closes[t]/sma50-1 if sma50 else 0,
                 closes[t]/sma200-1 if sma200 else 0, rsi7, rsi21, atr_pct,
                 closes[t]/peak63-1 if peak63 else 0, closes[t]/maxhigh-1 if maxhigh else 0,
                 closes[t]/minlow-1 if minlow else 0, math.sin(2*math.pi*weekday/5),
                 math.cos(2*math.pi*weekday/5)]
        rows.append([ret_1, ret_5, ret_10, sma_gap, vol_20, rsi, volume_ratio, momentum_20, *extra])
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
