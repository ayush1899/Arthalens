"""Purged pooled forecasts and long-only replays. Research only, no order interface."""

import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler

from app.ml import ranker
from app.ml.features_legacy import FEATURE_NAMES

# Avoid nonstationary price levels and duplicated momentum indicators.
INPUTS = (
    "ret_1",
    "ret_5",
    "ret_21",
    "ret_63",
    "volatility_20",
    "close_location",
    "gap_pct",
    "volume_ratio",
    "sma200_gap",
)


def design(panel):
    cols = [FEATURE_NAMES.index(k) for k in INPUTS]
    z = panel[:, :, cols]
    return np.concatenate((z, z - z.mean(axis=1, keepdims=True)), axis=2)


def forecast(x, realized, origin, count, horizon=1):
    """At close t use only labels whose exit precedes t, never a future quote."""
    stop = origin - horizon
    if stop < 60 or count < 1 or horizon < 1 or int(stop * 0.75) <= horizon:
        raise ValueError("Insufficient resolved history")
    train = x[:stop].reshape(-1, x.shape[-1])
    returns = realized[:stop].ravel()
    test = x[origin : origin + count].reshape(-1, x.shape[-1])
    # Select shrinkage on a chronological inner window. Label horizons cannot overlap it.
    boundary = int(stop * 0.75)
    n = x.shape[1]
    split = (boundary - horizon) * n
    val = boundary * n
    values = np.clip(returns, -0.10 * np.sqrt(horizon), 0.10 * np.sqrt(horizon))
    labels = returns > 0

    def candidates(a, b, r, y):
        scaler = StandardScaler().fit(a)
        a = scaler.transform(a).clip(-4, 4)
        b = scaler.transform(b).clip(-4, 4)
        predictions = [np.full(len(b), r.mean())]
        chances = [np.full(len(b), y.mean())]
        for penalty in (0.01, 0.1, 1.0, 4.0):
            strength = penalty * len(r)
            predictions.append(Ridge(alpha=strength).fit(a, r).predict(b))
            if y.any() and not y.all():
                params = {"alpha": strength} if "alpha" in LogisticRegression().get_params() else {"C": 1 / strength}
                chances.append(LogisticRegression(max_iter=300, **params).fit(a, y).predict_proba(b)[:, 1])
            else:
                chances.append(chances[0])
        return np.array(predictions), np.array(chances)

    valid_r, valid_p = candidates(train[:split], train[val:], values[:split], labels[:split])
    pick_r = int(np.argmin(np.mean((valid_r - values[val:]) ** 2, axis=1)))
    pick_p = int(np.argmin(np.mean((valid_p - labels[val:]) ** 2, axis=1)))
    full_r, full_p = candidates(train, test, values, labels)
    estimate = full_r[pick_r]
    probabilities = full_p[pick_p]
    return probabilities.reshape(count, -1), estimate.reshape(count, -1)


def summary(series):
    wealth = np.r_[1.0, np.cumprod(1 + np.asarray(series))]
    return {"return": float(wealth[-1] - 1), "drawdown": float(np.min(wealth / np.maximum.accumulate(wealth) - 1))}


def rebalanced(opens, weights, fee):
    """Mark to market every open. Charge traded notional on entry, changes and final sale."""
    if fee < 0 or fee >= 1 or not np.isfinite(opens).all() or np.any(opens <= 0):
        raise ValueError("Invalid costs or fills")
    units = np.zeros(opens.shape[1])
    cash = 1.0
    nav = [cash]
    turnover = 0.0
    for i, prices in enumerate(opens):
        value = cash + units @ prices
        if i in weights or i == len(opens) - 1:
            target = weights[i] if i < len(opens) - 1 else np.zeros_like(units)
            if np.any(target < 0) or not np.isfinite(target).all() or target.sum() > 1 + 1e-10:
                raise ValueError("Long only, no leverage")
            after = value
            for _ in range(20):
                traded = np.abs(after * target - units * prices).sum()
                after = value - fee * traded
            turnover += traded / value
            cash = after * (1 - target.sum())
            units = target * after / prices
            if cash < -1e-9 or not np.isclose(cash + units @ prices + fee * traded, value):
                raise ValueError("Cash reconciliation failed")
        nav.append(cash + units @ prices)
    return {**summary(np.diff(nav) / nav[:-1]), "turnover": float(turnover)}


def evaluate(panel, cost_bps=20):
    names, days, features, intraday, quotes = ranker.panel(panel)
    x = design(features)
    opens = quotes[:, :, 0].T
    closes = quotes[:, :, 1].T
    fee = cost_bps / 10000
    if not 0 <= fee < 0.05:
        raise ValueError("Invalid trading cost")
    start = int(0.70 * len(intraday))
    result = {
        "cost_bps": cost_bps,
        "first_trade": str(days[start + 1]),
        "end": str(days[-1]),
        "production_eligible": False,
    }
    for key, ret, cut in [
        ("open_close", intraday, start),
        ("close_close", closes[1:] / closes[:-1] - 1, int(0.8 * len(intraday))),
    ]:
        predictions = [forecast(x, ret, t, min(21, len(ret) - t)) for t in range(cut, len(ret), 21)]
        prob = np.vstack([p for p, _ in predictions])
        expected = np.vstack([v for _, v in predictions])
        actual = ret[cut:] > 0
        baseline = (ret[: cut - 1] > 0).mean(axis=0)
        result[key] = {
            "sessions": len(actual),
            "accuracy": float(((prob >= 0.5) == actual).mean()),
            "baseline_accuracy": float(((baseline >= 0.5) == actual).mean()),
            "brier": float(((prob - actual) ** 2).mean()),
            "baseline_brier": float(((baseline - actual) ** 2).mean()),
            "by_symbol": {s: float(((prob[:, i] >= 0.5) == actual[:, i]).mean()) for i, s in enumerate(names)},
        }
        if key == "open_close":
            pick = expected.argmax(axis=1)
            active = expected.max(axis=1) > fee
            gross = ret[cut:][np.arange(len(pick)), pick]
            result["daily"] = {
                "trades": int(active.sum()),
                "sessions": len(active),
                "net": summary(np.where(active, gross - fee, 0)),
                "forced": summary(gross - fee),
                "gross": summary(np.where(active, gross, 0)),
            }
    horizon = 21
    target = opens[1 + horizon :] / opens[1:-horizon] - 1
    weights = {}
    for t in range(start, len(target), horizon):
        _, expected = forecast(x, target, t, 1, horizon)
        # Each name has a fixed risk budget. Unused allocations stay in cash.
        weights[t - start] = (expected[0] > fee).astype(float) / len(names)
    prices = opens[start + 1 : start + max(weights) + horizon + 2]
    equal = {i: np.ones(len(names)) / len(names) for i in weights}
    result["swing"] = {
        "rebalances": len(weights),
        "last_exit": str(days[start + max(weights) + horizon + 1]),
        "net": rebalanced(prices, weights, fee / 2),
        "gross": rebalanced(prices, weights, 0),
        "equal": rebalanced(prices, equal, fee / 2),
        "cash_return": 0.0,
    }
    return result
