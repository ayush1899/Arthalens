"""Monthly risk budget using only information at the decision close."""

import numpy as np

from app.ml.features_legacy import FEATURE_NAMES
from app.ml.stock_transfer import HORIZON, cautious_weights
from app.ml.turnover_research import rebalanced


def risk_replay(raw, scores, opens, fee):
    weights = cautious_weights(scores, fee)
    exposure = {}
    for i in range(0, len(scores), HORIZON):
        vol = np.median(raw[i, :, FEATURE_NAMES.index("volatility_20")]) * np.sqrt(252)
        breadth = np.mean(raw[i, :, FEATURE_NAMES.index("ret_63")] > 0)
        exposure[i] = float(min(1, 0.20 / max(vol, 0.01)) * (0.5 if breadth < 0.5 else 1))
    plans = {
        "managed": {i: w * exposure[i] for i, w in weights.items()},
        "matched": {i: np.full(len(w), exposure[i] / len(w)) for i, w in weights.items()},
    }
    return {
        k: {name: rebalanced(opens, w, c) for name, c in (("gross", 0), ("net", fee), ("stress", 2 * fee))}
        for k, w in plans.items()
    }, list(exposure.values())


def half_budget(raw, scores, opens, fee):
    """Constant risk allocation with a limited inverse volatility tilt."""
    active = cautious_weights(scores, fee)
    plans = {"half_equal": {}, "half_candidate": {}, "defensive": {}}
    for i, w in active.items():
        inverse = 1 / np.maximum(raw[i, :, FEATURE_NAMES.index("volatility_20")], 0.005)
        tilt = np.clip(inverse / np.mean(inverse), 0.5, 1.5)
        target = w * (0.75 + 0.25 * tilt)
        plans["half_equal"][i] = np.full(len(w), 0.5 / len(w))
        plans["half_candidate"][i] = 0.5 * w
        plans["defensive"][i] = 0.5 * target / target.sum()
    return {
        key: {
            name: rebalanced(opens, weights, cost) for name, cost in (("net", fee), ("gross", 0), ("stress", fee * 2))
        }
        for key, weights in plans.items()
    }
