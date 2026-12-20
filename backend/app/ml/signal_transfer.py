"""Train-only signal selection and independent issuer replay for private research."""

import hashlib

import numpy as np
from scipy.stats import rankdata
from xgboost import XGBClassifier

from app.ml.features_legacy import FEATURE_NAMES
from app.ml.ranker import panel
from app.ml.stock_transfer import HORIZON, cautious_weights, fit_frozen, predict_frozen, specification
from app.ml.turnover_research import design, rebalanced


def signals(raw):
    """All cross-sectional calculations use only the current decision date."""

    def col(name):
        return raw[:, :, FEATURE_NAMES.index(name)]

    vol = np.maximum(col("volatility_20"), 0.003)
    shock = np.clip(col("ret_1") / vol, -5, 5)
    gap = np.log1p(col("gap_pct")) / vol
    intraday = shock - gap
    trend = np.log1p(col("ret_252")) - np.log1p(col("ret_21"))
    volume = np.clip(col("volume_z20"), -3, 3)
    location = col("close_location") - 0.5
    extra = np.stack(
        [
            shock,
            gap,
            intraday,
            trend,
            trend / vol,
            col("ret_5") / vol,
            col("volatility_5") / np.maximum(col("volatility_60"), 0.003),
            col("drawdown_63"),
            col("high_52w_gap"),
            col("rsi_7"),
            col("rsi_21"),
            col("range_pct") / vol,
            volume,
            volume * location,
            volume * shock,
            location * abs(shock),
            np.sign(shock) * shock**2,
            col("weekday_sin"),
            col("weekday_cos"),
        ],
        axis=-1,
    )
    ranks = (rankdata(extra[:, :, :13], axis=1) - 0.5) / raw.shape[1] - 0.5
    return np.concatenate([design(raw), extra, ranks], axis=-1)


def fit(raw, quotes, end):
    # Exclude the entire decision session, including its close, from all labels.
    raw, quotes = raw[:end], quotes[:end]
    x = signals(raw)
    wider = fit_frozen(x, quotes, end)
    plain = fit_frozen(design(raw), quotes, end)
    y = quotes[1:, :, 1] > quotes[:-1, :, 1]
    tree = XGBClassifier(
        n_estimators=90,
        max_depth=3,
        learning_rate=0.05,
        min_child_weight=50,
        reg_lambda=12,
        colsample_bytree=0.8,
        tree_method="hist",
        n_jobs=2,
        random_state=17,
    )
    tree.fit(x[:-1].reshape(-1, x.shape[-1]), y.ravel().astype(int))
    return plain, wider, tree


def predict(models, raw):
    plain, wider, tree = models
    x = signals(raw)
    p, s = predict_frozen(plain, design(raw))
    q, t = predict_frozen(wider, x)
    g = tree.predict_proba(x.reshape(-1, x.shape[-1]))[:, 1].reshape(p.shape)
    return {"standard": p, "enhanced": q, "blend": (p + q + 2 * g) / 4}, {"standard": s, "enhanced": t}


def replay(scores, opens, fee):
    equal = {i: np.full(opens.shape[1], 1 / opens.shape[1]) for i in range(0, len(opens) - 1, HORIZON)}
    weights = {"equal": equal, **{k: cautious_weights(v, fee) for k, v in scores.items()}}
    return {
        k: {name: rebalanced(opens, w, c) for name, c in (("net", fee), ("stress", 2 * fee), ("gross", 0))}
        for k, w in weights.items()
    }


def direction(predictions, q):
    actual = q[1:-1, :, 1] > q[:-2, :, 1]
    hits = {k: (v >= 0.5) == actual for k, v in predictions.items()}
    metrics = {
        k: {"accuracy": float(hits[k].mean()), "brier": float(np.mean((p - actual) ** 2))}
        for k, p in predictions.items()
    }
    return metrics, hits


def validate(raw, q, end, fee):
    # Fit once before a trailing validation block. The final liquidation precedes the holdout.
    origin = end - 2 - min(36, (end - 84) // HORIZON) * HORIZON
    if end - origin - 2 < HORIZON * 4:
        raise ValueError("Insufficient validation dates")
    p, s = predict(fit(raw, q, origin), raw[origin : end - 2])
    metrics, _ = direction(p, q[origin:end])
    portfolios = replay(s, q[origin + 1 : end, :, 0], fee)
    return {
        "classifier": min(metrics, key=lambda k: metrics[k]["brier"]),
        "portfolio": max(portfolios, key=lambda k: portfolios[k]["stress"]["return"]),
        "direction": metrics,
        "portfolios": portfolios,
        "origin": origin,
    }


def experiment(train, test, prior, exchange):
    if set(train) & set(test) or not set(prior) < set(train):
        raise ValueError("Invalid issuer split")
    cfg = specification(exchange)
    names, days, raw, _, quotes = panel(train)
    quotes = quotes.transpose(1, 0, 2)
    start = len(days) - 2 - cfg["holdout"]
    fee = cfg["one_way"]
    old = [i for i, n in enumerate(names) if n in prior]
    control = fit_frozen(design(raw[:start, old]), quotes[:start, old], start)
    selection = validate(raw, quotes, start, fee)
    models = fit(raw, quotes, start)
    # Only open the evaluation panel once choices and final parameters are fixed.
    held, dates, features, _, prices = panel(test)
    if days != dates:
        raise ValueError("Inconsistent calendars")
    data = features[start:-2]
    q = prices.transpose(1, 0, 2)[start:]
    p, s = predict(models, data)
    p["prior"], s["prior"] = predict_frozen(control, design(data))
    metrics, hits = direction(p, q)
    delta = hits[selection["classifier"]].astype(float) - hits["prior"]
    blocks = delta.reshape(-1, HORIZON, len(held)).mean(axis=(1, 2))
    samples = np.random.default_rng(17).choice(blocks, (4000, len(blocks))).mean(axis=1)
    return {
        "train": names,
        "prior": sorted(prior),
        "test": held,
        "last_train_label": str(days[start - 1]),
        "decision": str(days[start]),
        "entry": str(days[start + 1]),
        "exit": str(days[-1]),
        "blocks": len(blocks),
        "validation": selection,
        "direction": metrics,
        "always_up": float((q[1:-1, :, 1] > q[:-2, :, 1]).mean()),
        "accuracy_delta_interval": np.quantile(samples, [0.025, 0.975]).tolist(),
        "portfolios": replay(s, q[1:, :, 0], fee),
        "digest": hashlib.sha256(np.stack([*p.values(), *s.values()]).tobytes()).hexdigest(),
        "production_eligible": False,
    }, models
