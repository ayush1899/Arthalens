"""Frozen research comparisons. No live portfolio or serving connection."""

import numpy as np
from scipy.stats import rankdata

from app.ml.context_transfer import FEE, HORIZON, candidates, train_candidates
from app.ml.features_legacy import FEATURE_NAMES
from app.ml.signal_transfer import direction, replay
from app.ml.stock_transfer import fit_frozen, predict_frozen, specification


def normalized(x):
    """Normalize price moves by trailing risk, and contrast with same-session peers."""

    def c(name):
        return x[:, :, FEATURE_NAMES.index(name)]

    vol = np.maximum(c("volatility_20"), 0.004)
    shock = c("ret_1") / vol
    trend = (np.log1p(c("ret_252")) - np.log1p(c("ret_21"))) / vol
    pressure = c("close_location") - 0.5
    volume = c("volume_z20").clip(-3, 3)
    values = np.stack(
        [
            shock,
            c("ret_5") / vol,
            c("ret_21") / vol,
            trend,
            c("ret_63") / vol,
            c("gap_pct") / vol,
            c("range_pct") / vol,
            pressure,
            pressure * volume,
            shock * volume,
            vol,
            c("high_52w_gap"),
            c("drawdown_63"),
            c("rsi_7"),
            c("volatility_5") / vol,
            c("sma200_gap") / vol,
        ],
        axis=2,
    )
    ranks = (rankdata(values, axis=1) - 0.5) / x.shape[1] - 0.5
    return np.concatenate([ranks, values], axis=2)


def estimate(x, q):
    return train_candidates(x, q), fit_frozen(normalized(x), q, len(x))


def predictions(models, x, source):
    base, risk = models
    probabilities, scores = candidates(base, x)
    p, s = predict_frozen(risk, normalized(x))
    probabilities["risk_mix"] = 0.5 * p + 0.5 * probabilities["context"]
    scores["risk_mix"] = 0.5 * s + 0.5 * scores["enhanced"]
    if source is not None:
        a, b = candidates(source, x)
        probabilities["transfer"] = 0.5 * a["context"] + 0.5 * probabilities["context"]
        scores["transfer"] = 0.5 * b["enhanced"] + 0.5 * scores["enhanced"]
    return probabilities, scores


def choose(p, s, q):
    metrics, _ = direction(p, q)
    full = replay(s, q[1:, :, 0], FEE)
    half = (len(q) - 2) // (2 * HORIZON) * HORIZON
    if half < 2 * HORIZON:
        raise ValueError("Too few validation blocks")
    splits = []
    for i, j in [(0, half), (half, len(q) - 2)]:
        partial = replay({k: v[i:j] for k, v in s.items()}, q[i + 1 : j + 2, :, 0], FEE)
        splits.append({k: v["stress"]["return"] - partial["equal"]["stress"]["return"] for k, v in partial.items()})
    # Require both independent replays to cover doubled fees and at least 5 bp overall.
    allowed = ["equal"] + [
        k
        for k in s
        if all(w[k] > 0 for w in splits) and full[k]["stress"]["return"] > full["equal"]["stress"]["return"] + 0.0005
    ]
    return {
        "classifier": min(metrics, key=lambda k: metrics[k]["brier"]),
        "allocation": max(allowed, key=lambda k: full[k]["stress"]["return"]),
        "metrics": metrics,
        "returns": full,
        "split_excess": splits,
    }


def bounds(n, exchange):
    start = n - 2 - specification(exchange)["holdout"]
    blocks = min(36, (start - 84) // HORIZON)
    if blocks < 4:
        raise ValueError("Insufficient resolved training history")
    return start - 2 - blocks * HORIZON, start


def run(names, days, x, q, prior, held, test, prices, exchange, source=None):
    if set(names) & set(held) or not set(prior) < set(names) or len(held) < 3:
        raise ValueError("Invalid universe")
    cut, start = bounds(len(days), exchange)
    if source is not None and (source["end"] >= days[0] or set(source["names"]) & set(held)):
        raise ValueError("Transfer overlap")
    donor = None if source is None else source["model"]
    old = [i for i, name in enumerate(names) if name in prior]
    a, b = x[:start, old], q[:start, old]
    valp, vals = candidates(train_candidates(a[:cut], b[:cut]), a[cut:-2])
    oldval = choose(valp, vals, b[cut:])
    # The prior release selected by aggregate stressed return alone.
    oldkey = max(oldval["returns"], key=lambda k: oldval["returns"][k]["stress"]["return"])
    previous = train_candidates(a, b)
    inner = estimate(x[:cut], q[:cut])
    p, s = predictions(inner, x[cut : start - 2], donor)
    choice = choose(p, s, q[cut:start])
    final = estimate(x[:start], q[:start])
    blind = test[start:-2]
    p, s = predictions(final, blind, donor)
    oldp, olds = candidates(previous, blind)
    p["previous"] = oldp[oldval["classifier"]]
    if oldkey != "equal":
        s["previous"] = olds[oldkey]
    metrics, hits = direction(p, prices[start:])
    portfolios = replay(s, prices[start + 1 :, :, 0], FEE)
    if oldkey == "equal":
        portfolios["previous"] = portfolios["equal"]
    delta = hits[choice["classifier"]].astype(float) - hits["previous"]
    blocks = delta.reshape(-1, HORIZON, len(held)).mean(axis=(1, 2))
    draws = np.random.default_rng(71).choice(blocks, (4000, len(blocks))).mean(axis=1)
    report = {
        "training": names,
        "prior": sorted(prior),
        "held": held,
        "validation": choice,
        "control": [oldval["classifier"], oldkey],
        "last_label": str(days[start - 1]),
        "entry": str(days[start + 1]),
        "end": str(days[-1]),
        "blocks": len(blocks),
        "direction": metrics,
        "portfolios": portfolios,
        "production_eligible": False,
        "always_up": float((prices[start + 1 : -1, :, 1] > prices[start:-2, :, 1]).mean()),
        "source_end": None if source is None else str(source["end"]),
        "interval": np.quantile(draws, [0.025, 0.975]).tolist(),
    }
    return report, final, {"model": inner[0], "names": names, "end": days[cut - 1]}
