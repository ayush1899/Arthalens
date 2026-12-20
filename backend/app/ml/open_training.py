"""Retrospective next-observation research. No daily equity or trading eligibility."""

import json
import os
from datetime import UTC, datetime

import numpy as np

from app.ml.features_legacy import FeatureMatrix
from app.services.open_series import ROOT, SOURCES, acquire


def features(series):
    dates, values = zip(*series, strict=True)
    levels = np.array(values, dtype=float)
    if len(levels) < 32 or not np.all(np.isfinite(levels)) or min(levels) <= 0 or sorted(set(dates)) != list(dates):
        raise ValueError("Expected ordered positive levels")
    log = np.log(levels)
    changes = np.diff(log)
    names = ["log_change_" + str(n) for n in (1, 2, 3, 6, 12, 24)] + ["volatility_6", "volatility_24", "drawdown_24"]
    rows = []
    for i in range(24, len(values)):
        rows.append(
            [log[i] - log[i - n] for n in (1, 2, 3, 6, 12, 24)]
            + [changes[i - 6 : i].std(), changes[i - 24 : i].std(), log[i] - max(log[i - 23 : i + 1])]
        )
    return FeatureMatrix(list(dates[24:]), rows, list(values[24:]), names)


def train(key):
    folder, meta, series = acquire(key)
    return train_matrix(key, folder, meta, features(series))


def train_matrix(key, folder, meta, fm):
    import torch
    from catboost import CatBoostClassifier
    from lightgbm import LGBMClassifier
    from sklearn.metrics import log_loss
    from xgboost import XGBClassifier

    from app.ml.research_benchmarks import benchmark_optional_models

    x = np.asarray(fm.rows)
    y = (np.diff(fm.closes) > 0).astype(int)
    split = int(len(y) * 0.8)
    train_x, train_y = x[: split - 1], y[: split - 1]
    test_x, test_y = x[split:-1], y[split:]
    assert fm.dates[len(train_y)] < fm.dates[split]
    models = {
        "xgboost": XGBClassifier(n_jobs=2, n_estimators=70, max_depth=3, learning_rate=0.04, random_state=42),
        "lightgbm": LGBMClassifier(
            n_jobs=2, n_estimators=70, max_depth=3, num_leaves=7, learning_rate=0.04, verbosity=-1, random_state=42
        ),
        "catboost": CatBoostClassifier(
            thread_count=2,
            iterations=70,
            depth=3,
            learning_rate=0.04,
            random_seed=42,
            verbose=False,
            allow_writing_files=False,
        ),
    }
    report = dict(
        meta,
        trained_at=datetime.now(UTC).isoformat(),
        features=fm.feature_names,
        target="next observation strictly higher",
        training_rows=len(train_y),
        test_rows=len(test_y),
        train_last_target=fm.dates[split - 1],
        first_test_origin=fm.dates[split],
        last_test_target=fm.dates[-1],
        production_eligible=False,
        metrics={},
    )
    if meta.get("scope") == "private non-commercial research only":
        # Shrink noisy per-security fits, especially with short BSE histories.
        models["xgboost"].set_params(max_depth=2, min_child_weight=12, reg_lambda=15, n_estimators=35)
        models["lightgbm"].set_params(max_depth=2, num_leaves=4, min_child_samples=50, reg_lambda=15, n_estimators=35)
        models["catboost"].set_params(depth=2, l2_leaf_reg=15, iterations=35)
    predictions = {"actual": test_y, "base_rate": np.full(len(test_y), train_y.mean())}
    for name, model in models.items():
        model.fit(train_x, train_y)
        predictions[name] = model.predict_proba(test_x)[:, 1]
        if name == "xgboost":
            model.save_model(str(folder / "model.ubj"))
        elif name == "catboost":
            model.save_model(str(folder / "model.cbm"))
        else:
            model.booster_.save_model(str(folder / "model.txt"))
    predictions["mean_ensemble"] = np.mean([predictions[k] for k in models], axis=0)
    for name, p in predictions.items():
        if name == "actual":
            continue
        report["metrics"][name] = {
            "accuracy": float(((p >= 0.5) == test_y).mean()),
            "log_loss": float(log_loss(test_y, p, labels=[0, 1])),
            "brier": float(np.mean((p - test_y) ** 2)),
        }
    np.savez(folder / "holdout.npz", origin=fm.dates[split:-1], target=fm.dates[split + 1 :], **predictions)
    print(key, report["metrics"], flush=True)
    torch.manual_seed(42)
    np.random.seed(42)
    report["neutral_band"] = 0.0005 if key == "usd_inr" else 0.005
    optional = benchmark_optional_models(fm, horizon=1, neutral_band=report["neutral_band"])
    if key == "india_shares":
        regime = optional["models"].get("filtered_hmm", {})
        if "daily_volatility_pct" in regime:
            regime["monthly_volatility_pct"] = regime.pop("daily_volatility_pct")
    report["research"] = optional
    print(key, {k: v.get("status") for k, v in optional["models"].items()}, flush=True)
    (folder / "evaluation.json").write_text(json.dumps(report, allow_nan=False, indent=2), encoding="utf8")
    return report


def main():
    reports = {k: train(k) for k in SOURCES}
    temp = ROOT / "latest.tmp"
    temp.write_text(json.dumps(reports, indent=2, allow_nan=False), encoding="utf8")
    os.replace(temp, ROOT / "latest.json")
    from app.ml.open_audit import publish

    publish(reports)


if __name__ == "__main__":
    main()
