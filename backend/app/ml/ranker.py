"""Daily cross-sectional research model with purged tuning and independent cash replay."""

import hashlib

import numpy as np
from scipy.stats import rankdata
from xgboost import XGBRanker

from app.ml.features import FEATURE_NAMES, build_features


def panel(history):
    """Require identical trading calendars, with no implicit filling of suspensions."""
    names = sorted(history)
    if len(names) < 3:
        raise ValueError("Need at least three securities")
    calendars = [[b["bar_date"] for b in history[s]] for s in names]
    days = calendars[0]
    if not all(d == days for d in calendars) or sorted(set(days)) != days:
        raise ValueError("Unaligned or duplicate sessions")
    if len(days) < 252 + 120:
        raise ValueError("Need 372 or more aligned sessions")
    matrices = [build_features(history[s]) for s in names]
    x = np.stack([m.rows[-(len(days) - 252) :] for m in matrices], axis=1)
    quotes = np.array([[[bar["open"], bar["close"]] for bar in history[s][252:]] for s in names])
    if not np.isfinite(x).all() or not np.isfinite(quotes).all() or np.any(quotes <= 0):
        raise ValueError("Invalid panel")
    # Decide after t close. Fill and exit on t+1.
    y = (quotes[:, 1:, 1] / quotes[:, 1:, 0] - 1).T
    return names, days[252:], x, y, quotes


def predict(model, x):
    return model.predict(x.reshape(-1, x.shape[-1])).reshape(x.shape[:2])


def fit(x, y, depth, trees):
    model = XGBRanker(
        objective="rank:pairwise", n_estimators=trees, max_depth=depth, learning_rate=0.06, n_jobs=1, random_state=42
    )
    # Preserve ties and use a bounded number of relevance levels.
    grades = np.floor((rankdata(y, axis=1) - 1) * 10 / y.shape[1])
    model.fit(x.reshape(-1, x.shape[-1]), grades.ravel(), group=[x.shape[1]] * len(x))
    return model


def rank_ic(scores, realized):
    a, b = (rankdata(values, axis=1) for values in (scores, realized))
    a -= a.mean(axis=1, keepdims=True)
    b -= b.mean(axis=1, keepdims=True)
    norm = np.sqrt((a * a).sum(axis=1) * (b * b).sum(axis=1))
    return np.divide((a * b).sum(axis=1), norm, out=np.zeros(len(scores)), where=norm > 0)


def replay(scores, quotes, costs_bps):
    """Two independent calculations with fully invested fractional units and round-trip costs."""
    if not 0 <= costs_bps < 10000:
        raise ValueError("Invalid cost assumption")
    fee = costs_bps / 10000
    winners = scores.argmax(axis=1)
    prices = quotes[winners, np.arange(len(winners))]
    returns = prices[:, 1] / prices[:, 0] - 1 - fee
    nav = np.cumprod(1 + returns)
    cash = 1.0
    for i, row in enumerate(scores):
        selected = max(range(len(row)), key=row.__getitem__)
        units = cash / quotes[selected, i, 0]
        cash = units * quotes[selected, i, 1] - cash * fee
        if abs(cash - nav[i]) > 1e-8:
            raise ValueError("Independent replay diverged")
    curve = np.r_[1, nav]
    return returns, float(np.min(curve / np.maximum.accumulate(curve) - 1))


def train(history, trials=0, costs_bps=20, incumbent=None):
    names, days, x, y, quotes = panel(history)
    cut = int(0.7 * len(y))
    fit_end = cut - 1
    split = int(0.7 * fit_end)
    params = {"depth": 3, "trees": 60}
    if trials:
        import optuna

        def objective(trial):
            candidate = fit(
                x[: split - 1],
                y[: split - 1],
                trial.suggest_int("depth", 2, 5),
                trial.suggest_int("trees", 30, 120, step=30),
            )
            return float(rank_ic(predict(candidate, x[split:fit_end]), y[split:fit_end]).mean())

        study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=42))
        study.optimize(objective, n_trials=trials, n_jobs=1)
        params = study.best_params
    model = fit(x[:fit_end], y[:fit_end], **params)
    scores = predict(model, x[cut:-1])
    actual = y[cut:]
    returns, drawdown = replay(scores, quotes[:, cut + 1 :], costs_bps)
    excess = returns - actual.mean(axis=1) + costs_bps / 10000
    if incumbent is not None:
        reference, _ = replay(predict(incumbent, x[cut:-1]), quotes[:, cut + 1 :], costs_bps)
        advantage = returns - reference
    else:
        advantage = excess
    ic = rank_ic(scores, actual)
    # Moving-block bootstrap on contiguous five-session blocks.
    n = len(ic)
    indices = np.random.default_rng(42).integers(0, n - 4, (500, (n + 4) // 5, 1)) + np.arange(5)
    samples = advantage[indices.reshape(500, -1)[:, :n]].mean(axis=1)
    lower = float(np.quantile(samples, 0.025))
    reference = np.quantile(x[:fit_end].reshape(-1, x.shape[-1]), [0.01, 0.99], axis=0)
    metrics = {
        "sessions": n,
        "mean_ic": float(ic.mean()),
        "net_return": float(np.prod(1 + returns) - 1),
        "excess_daily": float(excess.mean()),
        "lower_advantage": lower,
        "max_drawdown": drawdown,
        "costs_bps": costs_bps,
        "test_start": str(days[cut]),
        "test_end": str(days[-1]),
        "training_end": str(days[fit_end]),
        "feature_bounds": reference.tolist(),
        "params": params,
        "symbols": names,
        "features": FEATURE_NAMES,
        "forecast_target": "next session open to close",
    }
    metrics["passed"] = bool(
        n >= 60
        and lower > 0
        and drawdown > -0.2
        and ic.mean() > 0
        and excess.mean() > 0
        and returns.mean() > 0
        and all(v.mean() > 0 for v in np.array_split(advantage, 3))
    )
    return bytes(model.get_booster().save_raw(raw_format="ubj")), metrics


def load_model(blob, digest, metrics):
    if hashlib.sha256(blob).hexdigest() != digest or metrics["features"] != FEATURE_NAMES:
        raise ValueError("Artifact integrity or feature contract mismatch")
    model = XGBRanker(n_jobs=1)
    model.load_model(bytearray(blob))
    return model


def ranking(history, model, metrics):
    names, days, x, _, _ = panel(history)
    if names != metrics["symbols"]:
        raise ValueError("Universe changed")
    scores = predict(model, x[-1:])[0]
    low, high = np.asarray(metrics["feature_bounds"])
    recent = x[-20:]
    drift = float(((recent < low) | (recent > high)).mean())
    return {
        "date": str(days[-1]),
        "outside_range_fraction": drift,
        "drift": drift > 0.15,
        "rankings": [{"symbol": names[i], "score": float(scores[i])} for i in np.argsort(-scores)],
    }
