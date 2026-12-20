"""Close-time research features. Release-day observations are embargoed."""

from bisect import bisect_left
from datetime import date

import numpy as np

from app.ml.features_legacy import FEATURE_NAMES
from app.ml.signal_transfer import signals


def events(names, days, releases, flows):
    out = np.zeros((len(days), len(names), 10))
    seen = set()
    for r in sorted(releases, key=lambda a: a["published"]):
        pub = date.fromisoformat(r["published"])
        key = r["symbol"], pub
        if key in seen or not r["source"].startswith("https://") or date.fromisoformat(r["period"]) >= pub:
            raise ValueError("Invalid filing")
        seen.add(key)
        if r["symbol"] not in names:
            continue
        idx = names.index(r["symbol"])
        start = bisect_left(days, pub)
        while start < len(days) and days[start] <= pub:
            start += 1
        actual, prior, sales = r["profit"], r["prior_profit"], r["revenue"]
        if sales <= 0 or not np.isfinite([actual, prior, sales]).all():
            raise ValueError("Invalid reported values")
        surprise = (actual - prior) / max(abs(prior), 1)
        consensus = None
        if "estimate" in r:
            if date.fromisoformat(r["estimate_day"]) >= pub or not r["estimate_source"].startswith("https://"):
                raise ValueError("Estimate must predate results")
            consensus = (actual - r["estimate"]) / max(abs(r["estimate"]), 1)
        for t in range(start, len(days)):
            age = (days[t] - pub).days
            if age > 120:
                break
            out[t, idx, 8:] = [consensus or 0, float(consensus is not None)]
            out[t, idx, :5] = [
                actual / sales,
                np.log1p(sales),
                np.clip(surprise, -2, 2),
                np.exp(-age / 30) * np.clip(surprise, -2, 2),
                1,
            ]
    dates = sorted(flows)
    for i, day in enumerate(days):
        j = bisect_left(dates, day) - 1
        if j >= 0 and (day - dates[j]).days <= 4:
            fii, dii = flows[dates[j]]
            out[i, :, 5:8] = [np.arcsinh(fii / 1000), np.arcsinh(dii / 1000), 1]
    return out


def design(raw, extra):
    def col(k):
        return raw[:, :, FEATURE_NAMES.index(k)]

    trend = col("ret_63").mean(axis=1, keepdims=True)
    volatility = col("volatility_20").mean(axis=1, keepdims=True)
    # Fixed rules, no future quantiles or smoothed state probabilities.
    down = (trend < 0).astype(float)
    stress = (volatility > 0.02).astype(float)
    move = col("ret_1")
    regime = np.stack(
        [
            down + 0 * move,
            stress + 0 * move,
            down * move,
            stress * move,
            down * col("ret_21"),
            volatility * col("close_location"),
            move * extra[:, :, 5],
            move * extra[:, :, 6],
        ],
        axis=2,
    )
    return np.concatenate([signals(raw), extra, regime], axis=2)
