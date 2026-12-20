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
