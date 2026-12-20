"""Historical issuer and date transfer with a separate latest-session forecast."""

import numpy as np
from scipy.stats import rankdata
from sklearn.linear_model import Ridge

from app.ml.features_legacy import FEATURE_NAMES
from app.ml.signal_transfer import direction, fit, predict, replay, signals
from app.ml.stock_transfer import HORIZON, fit_frozen, predict_frozen

FEE = 0.001
# End before the first decision of the previous evaluation, even on a newer snapshot.
CUTOFF = {"NSE": "2023-11-30", "BSE": "2026-06-17"}
BLOCKS = {"NSE": 24, "BSE": 3}


def context(raw):
    """Same-session breadth, dispersion and interactions with stock-specific shocks."""

    def col(key):
        return raw[:, :, FEATURE_NAMES.index(key)]

    base = signals(raw)
    returns = col("ret_1")
    vol = np.maximum(col("volatility_20"), 0.003)
    relative = (returns - returns.mean(axis=1, keepdims=True)) / vol
    breadth = (returns > 0).mean(axis=1, keepdims=True) - 0.5
    spread = returns.std(axis=1, keepdims=True)
    pressure = col("close_location") - 0.5
    surprise = np.clip(col("volume_z20"), -3, 3)
    market = np.broadcast_to(breadth, returns.shape)
    regime = np.broadcast_to(spread, returns.shape)
    extra = np.stack(
        [
            market,
            regime,
            market * relative,
            market * pressure,
            relative * surprise,
            pressure * regime,
            pressure * relative,
            pressure**3,
            relative,
            col("gap_pct") / vol * pressure,
            col("drawdown_63") * surprise,
        ],
        axis=-1,
    )
    return np.concatenate([base, extra], axis=-1)


def train_candidates(x, q):
    base = fit(x, q, len(x))
    z = context(x)
    model = fit_frozen(z, q, len(x))
    # Learn cross-sectional ranks, reducing the effect of isolated price jumps.
    outcomes = q[HORIZON + 1 :, :, 0] / q[1:-HORIZON, :, 0] - 1
    ranks = (rankdata(outcomes, axis=1) - 0.5) / outcomes.shape[1] - 0.5
    scaled = ((z[: len(outcomes)] - model["mean"]) / model["scale"]).clip(-4, 4)
    target = ranks * 0.16
    ridge = Ridge(alpha=0.2 * target.size).fit(scaled.reshape(target.size, -1), target.ravel())
    model["relative"] = ridge.coef_.tolist()
    model["offset"] = float(ridge.intercept_)
    return base, model


def candidates(models, x):
    base, model = models
    p, s = predict(base, x)
    prob, score = predict_frozen(model, context(x))
    p["context"] = (prob + p["blend"]) / 2
    s["rank_blend"] = (score + s["enhanced"]) / 2
    return p, s


def select(x, q):
    blocks = min(36, (len(x) - 84) // HORIZON)
    if blocks < 3:
        raise ValueError("Insufficient chronological validation")
    cut = len(x) - 2 - blocks * HORIZON
    p, s = candidates(train_candidates(x[:cut], q[:cut]), x[cut:-2])
    metrics, _ = direction(p, q[cut:])
    returns = replay(s, q[cut + 1 :, :, 0], FEE)
    return {
        "classifier": min(metrics, key=lambda k: metrics[k]["brier"]),
        "allocation": max(returns, key=lambda k: returns[k]["stress"]["return"]),
        "blocks": blocks,
        "metrics": metrics,
        "returns": returns,
    }


def experiment(names, days, x, q, held, test, prices, prior, ex):
    if set(names) & set(held) or not set(prior) < set(names) or len(held) < 3:
        raise ValueError("Invalid issuer split")
    end = sum(str(day) < CUTOFF[ex] for day in days)
    start = end - 2 - HORIZON * BLOCKS[ex]
    if start < 147 or end >= len(days):
        raise ValueError("Insufficient time split")
    old = [i for i, n in enumerate(names) if n in prior]
    a, b = x[:start, old], q[:start, old]
    # Repeat validation on the previous universe with only the previous candidates.
    cut = start - 2 - min(36, (start - 84) // HORIZON) * HORIZON
    p0, s0 = predict(fit(a, b, cut), a[cut:-2])
    m0, _ = direction(p0, b[cut:])
    r0 = replay(s0, b[cut + 1 :, :, 0], FEE)
    old_c = min(m0, key=lambda k: m0[k]["brier"])
    old_a = max(r0, key=lambda k: r0[k]["stress"]["return"])
    prior_fit = fit(a, b, start)
    choice = select(x[:start], q[:start])
    models = train_candidates(x[:start], q[:start])
    window = test[start : end - 2]
    actual = prices[start:end]
    p, s = candidates(models, window)
    prev, weights = predict(prior_fit, window)
    p["previous"] = prev[old_c]
    if old_a != "equal":
        s["previous"] = weights[old_a]
    metrics, hits = direction(p, actual)
    perf = replay(s, actual[1:, :, 0], FEE)
    if old_a == "equal":
        perf["previous"] = perf["equal"]
    delta = hits[choice["classifier"]].astype(float) - hits["previous"]
    blocks = delta.reshape(-1, HORIZON, len(held)).mean(axis=(1, 2))
    draws = np.random.default_rng(13).choice(blocks, (4000, len(blocks))).mean(axis=1)
    return {
        "train": names,
        "held": held,
        "prior": sorted(prior),
        "last_label": str(days[start - 1]),
        "decision": str(days[start]),
        "entry": str(days[start + 1]),
        "exit": str(days[end - 1]),
        "blocks": len(blocks),
        "selection": choice,
        "previous": [old_c, old_a],
        "direction": metrics,
        "portfolios": perf,
        "accuracy_interval": np.quantile(draws, [0.025, 0.975]).tolist(),
        "always_up": float((actual[1:-1, :, 1] > actual[:-2, :, 1]).mean()),
        "production_eligible": False,
    }
