"""Frozen chronological and issuer holdouts for private research."""

import hashlib
import json

import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler

from app.ml.ranker import panel
from app.ml.turnover_research import design, rebalanced

HORIZON = 21


def specification(exchange):
    # All experiments, including the original-size control, use identical blind dates.
    return {"holdout": 21 * (36 if exchange == "NSE" else 6), "one_way": 0.001}


def build(dataset):
    names, days, features, _, quotes = panel(dataset)
    return names, days, design(features), quotes.transpose(1, 0, 2)


def fit_frozen(x, quotes, boundary, horizon=HORIZON):
    """No observation on or after the first test decision can enter training."""
    # x[t] is known at close t. Direction exits at t+1 close.
    # Relative return enters at t+1 open and exits at t+1+horizon open.
    if boundary < horizon + 61 or boundary > len(x):
        raise ValueError("Insufficient fitting history")
    width = x.shape[-1]
    a = x[: boundary - 1].reshape(-1, width)
    changes = quotes[1:boundary, :, 1] / quotes[: boundary - 1, :, 1] - 1
    y = (changes.ravel() > 0).astype(int)
    scaler = StandardScaler().fit(a)
    scaled = scaler.transform(a).clip(-4, 4)
    # Strong shrinkage toward the training base rate, fixed before the issuer holdout.
    strength = 0.25 * len(y)
    params = {"alpha": strength} if "alpha" in LogisticRegression().get_params() else {"C": 1 / strength}
    classifier = LogisticRegression(max_iter=300, **params).fit(scaled, y)
    r = quotes[1 + horizon : boundary, :, 0] / quotes[1 : boundary - horizon, :, 0] - 1
    # Regress robust relative outcomes to avoid betting on the market intercept.
    r = np.clip(r, -0.25, 0.25)
    excess = r - r.mean(axis=1, keepdims=True)
    ridge = Ridge(alpha=0.25 * r.size).fit(scaled[: r.size], excess.ravel())
    return {
        "mean": scaler.mean_.tolist(),
        "scale": scaler.scale_.tolist(),
        "binary": classifier.coef_[0].tolist(),
        "intercept": float(classifier.intercept_[0]),
        "relative": ridge.coef_.tolist(),
        "offset": float(ridge.intercept_),
        "base": float(y.mean()),
        "direction_examples": len(y),
        "return_examples": r.size,
    }


def predict_frozen(model, x):
    z = ((x - model["mean"]) / model["scale"]).clip(-4, 4)
    return 1 / (1 + np.exp(-(z @ model["binary"] + model["intercept"]))), z @ model["relative"] + model["offset"]


def allocation(scores):
    # Hold half in the equal-weight portfolio and tilt half toward the top half.
    n = len(scores)
    if np.ptp(scores) < 1e-12:
        return np.ones(n) / n
    k = (n + 1) // 2
    w = np.full(n, 0.5 / n)
    w[np.argsort(-scores, kind="stable")[:k]] += 0.5 / k
    return w


def evaluate(train, blind, core, exchange):
    if set(train) & set(blind) or not set(core) <= set(train):
        raise ValueError("Issuer split violated")
    config = specification(exchange)
    days = [row["bar_date"] for row in next(iter(blind.values()))][252:]
    start = len(days) - 2 - config["holdout"]
    if start < 80:
        raise ValueError("Not enough sessions")
    # Fixed before revealing any blind outcomes. No blind rows in scaling or fitting.
    models = {}
    for label, universe in (("original_size", {s: train[s] for s in core}), ("expanded", train)):
        fitted, calendar, x, q = build(universe)
        if days != calendar:
            raise ValueError("Mismatched calendars")
        models[label] = dict(fit_frozen(x, q, start), symbols=fitted, last_label=str(days[start - 1]))
    return score(models, blind, exchange, expected_days=days)


def score(models, blind, exchange, expected_days=None):
    config = specification(exchange)
    names, days, test, quotes = build(blind)
    if expected_days is not None and days != expected_days:
        raise ValueError("Different evaluation dates")
    start = len(days) - 2 - config["holdout"]
    if start < 80:
        raise ValueError("Insufficient test dates")
    for model in models.values():
        if set(names) & set(model["symbols"]) or model["last_label"] != str(days[start - 1]):
            raise ValueError("Frozen issuer or time split violated")
    report = {
        "exchange": exchange,
        "test_symbols": names,
        "decision": str(days[start]),
        "first_fill": str(days[start + 1]),
        "last_exit": str(days[-1]),
        "sessions": config["holdout"],
        "models": models,
        "cost_per_side": config["one_way"],
        "production_eligible": False,
    }
    actual = quotes[start + 1 : -1, :, 1] > quotes[start:-2, :, 1]
    opens = quotes[start + 1 :, :, 0]
    offsets = range(0, len(actual), HORIZON)
    equal = {i: np.ones(len(names)) / len(names) for i in offsets}
    report["equal_weight"] = rebalanced(opens, equal, config["one_way"])
    report["always_up_accuracy"] = float(actual.mean())
    results = {}
    hits = {}
    for label, model in models.items():
        p, s = predict_frozen(model, test[start:-2])
        weights = {i: allocation(s[i]) for i in offsets}
        hit = (p >= 0.5) == actual
        hits[label] = hit
        results[label] = {
            "accuracy": float(hit.mean()),
            "brier": float(np.mean((p - actual) ** 2)),
            "base_accuracy": float(((model["base"] >= 0.5) == actual).mean()),
            "base_brier": float(np.mean((model["base"] - actual) ** 2)),
            "per_symbol": dict(zip(names, hit.mean(axis=0).tolist(), strict=True)),
            "net": rebalanced(opens, weights, config["one_way"]),
            "gross": rebalanced(opens, weights, 0),
            "double_cost": rebalanced(opens, weights, 2 * config["one_way"]),
            "blocks": len(weights),
            "prediction_digest": hashlib.sha256(np.stack([p, s]).tobytes()).hexdigest(),
        }
    report["results"] = results
    # Cluster correlated issuers by date before bootstrapping 21-session blocks.
    delta = hits["expanded"].astype(float) - hits["original_size"]
    blocks = delta.reshape(-1, HORIZON, len(names)).mean(axis=(1, 2))
    sample = np.random.default_rng(42).choice(blocks, size=(4000, len(blocks))).mean(axis=1)
    report["accuracy_change_interval"] = np.quantile(sample, [0.025, 0.975]).tolist()
    report["model_digest"] = hashlib.sha256(json.dumps(models, sort_keys=True).encode()).hexdigest()
    return report


def cautious_weights(scores, fee):
    """Shrink small relative forecasts toward equal weight, including round-trip costs."""
    n = scores.shape[1]
    active = np.zeros(n)
    weights = {}
    for i in range(0, len(scores), HORIZON):
        edge = scores[i] - scores[i].mean()
        residual = np.sign(edge) * np.maximum(abs(edge) - 2 * fee, 0)
        tilt = np.tanh(residual / 0.02)
        # Zero-sum target, maximum active exposure of 30% of each benchmark weight.
        active = 0.5 * active + 0.5 * 0.15 * (tilt - tilt.mean())
        weights[i] = (1 + active) / n
    return weights


def validate_tilt(x, quotes, start, fee):
    # End liquidation strictly before the first blind decision.
    blocks = min(36, (start - 84) // HORIZON)
    if blocks < 4:
        return {"enabled": False, "blocks": max(0, blocks)}
    origin = start - 2 - blocks * HORIZON
    inner = fit_frozen(x, quotes, origin)
    _, s = predict_frozen(inner, x[origin : start - 2])
    opens = quotes[origin + 1 : start, :, 0]
    active = cautious_weights(s, fee)
    passive = {i: np.full(s.shape[1], 1 / s.shape[1]) for i in active}
    trial = rebalanced(opens, active, 2 * fee)
    base = rebalanced(opens, passive, 2 * fee)
    return {"enabled": trial["return"] > base["return"], "blocks": blocks, "tilt": trial, "equal": base}


def audit_transfer(train, blind, core, exchange):
    report = evaluate(train, blind, core, exchange)
    cfg = specification(exchange)
    fee = cfg["one_way"]
    _, _, x, q = build(train)
    start = len(x) - 2 - cfg["holdout"]
    validation = validate_tilt(x, q, start, fee)
    _, _, test, quotes = build(blind)
    _, scores = predict_frozen(report["models"]["expanded"], test[start:-2])
    opens = quotes[start + 1 :, :, 0]
    small = cautious_weights(scores, fee)
    equal = {i: np.full(len(blind), 1 / len(blind)) for i in small}
    realized = opens[HORIZON::HORIZON] / opens[:-1:HORIZON] - 1
    spread = [float((allocation(scores[i]) - equal[i]) @ r) for i, r in zip(small, realized, strict=True)]
    report["mean_active_block_return"] = float(np.mean(spread))
    report["positive_active_blocks"] = sum(v > 0 for v in spread)
    report["validation"] = validation
    report["equal_gross"] = rebalanced(opens, equal, 0)
    report["cautious"] = {
        "net": rebalanced(opens, small, fee),
        "gross": rebalanced(opens, small, 0),
        "double_cost": rebalanced(opens, small, 2 * fee),
    }
    report["selected_net"] = report["cautious"]["net"] if validation["enabled"] else report["equal_weight"]
    return report
