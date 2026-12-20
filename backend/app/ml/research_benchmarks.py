"""Optional model experiments. They never produce production forecasts."""

from __future__ import annotations

from app.ml.features_legacy import FeatureMatrix, make_labels


def runtime_capabilities() -> dict:
    from importlib.util import find_spec

    packages = {
        "xgboost": "xgboost",
        "lightgbm": "lightgbm",
        "catboost": "catboost",
        "pytorch": "torch",
        "tft": "torch",
        "filtered_hmm": "numpy",
        "chronos_2": "chronos",
    }
    return {
        name: {
            "installed": find_spec(module) is not None,
            "role": "production_candidate" if name in {"xgboost", "lightgbm", "catboost"} else "research_only",
        }
        for name, module in packages.items()
    }


def benchmark_optional_models(fm: FeatureMatrix, *, horizon: int, neutral_band: float) -> dict:
    labels = make_labels(fm.closes, horizon, neutral_band)
    usable = [i for i, label in enumerate(labels) if label is not None]
    if len(usable) < 160:
        return {
            "status": "insufficient_history",
            "usable_rows": len(usable),
            "note": "Optional models require larger chronological holdouts.",
        }
    split = int(len(usable) * 0.8)
    train_ids, test_ids = usable[:split], usable[split:]
    if train_ids and test_ids:
        train_ids = [i for i in train_ids if i + horizon < test_ids[0]]
    result = {}
    try:
        import numpy as np
        from sklearn.metrics import accuracy_score, log_loss

        from app.ml.models.deep_learning import DeepLearningConfig, GRUModel, LSTMModel

        seq = 20
        if len(train_ids) > seq and len(test_ids) > 1:
            train_x = np.asarray([fm.rows[i - seq + 1 : i + 1] for i in train_ids if i >= seq - 1], dtype=float)
            train_y = np.asarray([labels[i] for i in train_ids if i >= seq - 1], dtype=int)
            test_x = np.asarray([fm.rows[i - seq + 1 : i + 1] for i in test_ids if i >= seq - 1], dtype=float)
            test_y = np.asarray([labels[i] for i in test_ids if i >= seq - 1], dtype=int)
            # Only past sequences enter validation. Exclude overlapping labels at its boundary.
            split_at = int(len(train_x) * 0.8)
            if split_at > horizon and len(test_x):
                for key, cls in (("lstm", LSTMModel), ("gru", GRUModel)):
                    model = cls(
                        DeepLearningConfig(
                            sequence_length=seq,
                            epochs=20,
                            hidden_size=16,
                            num_layers=1,
                            bidirectional=False,
                            early_stopping_patience=3,
                            batch_size=64,
                        )
                    )
                    stats = model.fit(
                        train_x[: split_at - horizon],
                        train_y[: split_at - horizon],
                        X_val=train_x[split_at:],
                        y_val=train_y[split_at:],
                        verbose=False,
                    )
                    probs = np.asarray(model.predict(test_x))
                    result[key] = {
                        "status": "evaluated",
                        "test_rows": len(test_y),
                        "epochs": stats["epochs_trained"],
                        "accuracy": float(accuracy_score(test_y, probs.argmax(axis=1))),
                        "log_loss": float(log_loss(test_y, probs, labels=[0, 1, 2])),
                    }
    except (ImportError, ValueError, RuntimeError, AttributeError) as exc:
        for key in ("lstm", "gru"):
            result.setdefault(key, {"status": "unavailable", "reason": str(exc)[:240]})
    if len(train_ids) >= 60 and test_ids:
        result.update(distribution_benchmark(fm, train_ids, test_ids, horizon))
    from app.ml.temporal_research import chronos_forecasts

    try:
        result["chronos_2"] = chronos_forecasts(np.asarray(fm.closes), np.asarray(test_ids[-12:]), horizon)
    except (ImportError, ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
        result["chronos_2"] = {"status": "unavailable", "reason": str(exc)[:160]}
    return {
        "status": "complete",
        "training_rows": len(train_ids),
        "test_rows": len(test_ids),
        "models": result,
        "split": "chronological 80/20 with horizon embargo",
        "production_eligible": False,
    }


def distribution_benchmark(fm, train_ids, test_ids, horizon):
    """Independent held-out evaluation of forward return and anomaly scores."""
    import numpy as np
    from sklearn.ensemble import GradientBoostingRegressor, IsolationForest
    from sklearn.metrics import mean_pinball_loss

    if horizon < 1 or max(train_ids) + horizon >= min(test_ids):
        raise ValueError("Unresolved labels overlap the test period")
    prices = np.asarray(fm.closes, dtype=float)
    features = np.asarray(fm.rows, dtype=float)
    train, test = np.asarray(train_ids), np.asarray(test_ids)
    from app.ml.temporal_research import filtered_regimes, online_blend, tft_forecasts

    calibration = train[-max(10, len(train) // 5) :]
    fit = train[train + horizon < calibration[0]]
    if len(fit) < 20:
        raise ValueError("Insufficient purged calibration history")
    y = prices[train + horizon] / prices[train] - 1
    actual = prices[test + horizon] / prices[test] - 1
    levels = [0.05, 0.5, 0.95]
    estimates = []
    for alpha in levels:
        model = GradientBoostingRegressor(loss="quantile", alpha=alpha, n_estimators=60, max_depth=2, random_state=42)
        model.fit(features[fit], prices[fit + horizon] / prices[fit] - 1)
        estimates.append(model.predict(features[np.r_[calibration, test]]))
    low, median, high = np.sort(estimates, axis=0)
    n = len(calibration)
    residual = np.maximum(low[:n] - y[-n:], y[-n:] - high[:n])
    radius = max(0.0, float(np.sort(residual)[int(np.ceil(0.90 * (n + 1))) - 1]))
    low, median, high = low[n:] - radius, median[n:], high[n:] + radius
    extra = {}
    candidates = {"quantile_median": median, "zero_return": np.zeros_like(median)}
    try:
        pred = tft_forecasts(features, prices, train, test, horizon)
        if not np.isfinite(pred).all():
            raise ValueError("Nonfinite TFT estimates")
        candidates["tft"] = pred[:, 1]
        extra["tft"] = {
            "status": "evaluated",
            "median_mae": float(abs(pred[:, 1] - actual).mean()),
            "coverage_90": float(((actual >= pred[:, 0]) & (actual <= pred[:, 2])).mean()),
        }
    except (ImportError, RuntimeError, ValueError) as exc:
        extra["tft"] = {"status": "unavailable", "reason": str(exc)[:160]}
    try:
        regime, calm, stressed = filtered_regimes(prices, train[-1])
        extra["filtered_hmm"] = {
            "status": "evaluated",
            "last_test_high_vol_probability": float(regime[test[-1]]),
            "daily_volatility_pct": [float(calm), float(stressed)],
        }
        forecasts = np.column_stack(list(candidates.values()))
        weights = online_blend(regime, forecasts, actual, test, horizon)
        extra["dynamic_ensemble"] = {
            "status": "evaluated",
            "mae": float(abs((forecasts * weights).sum(1) - actual).mean()),
            "equal_weight_mae": float(abs(forecasts.mean(1) - actual).mean()),
            "final_weights": dict(zip(candidates, weights[-1].tolist(), strict=True)),
        }
    except ValueError as exc:
        extra["filtered_hmm"] = {"status": "unavailable", "reason": str(exc)}
    detector = IsolationForest(random_state=42, n_jobs=1).fit(features[train])
    unusual = detector.predict(features[test]) == -1
    return {
        **extra,
        "quantile_returns": {
            "calibration_rows": n,
            "conformal_expansion": radius,
            "status": "evaluated",
            "pinball": [
                float(mean_pinball_loss(actual, pred, alpha=q))
                for pred, q in zip((low, median, high), levels, strict=True)
            ],
            "coverage_90": float(np.mean((low <= actual) & (actual <= high))),
            "mean_width": float(np.mean(high - low)),
            "median_mae": float(np.mean(np.abs(median - actual))),
            "zero_return_mae": float(np.mean(np.abs(actual))),
        },
        "isolation_forest": {"status": "evaluated", "unusual_rows": int(unusual.sum()), "test_rows": len(test_ids)},
    }
