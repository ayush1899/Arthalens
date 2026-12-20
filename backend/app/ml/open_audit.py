"""Reload saved models and verify performance against original source observations."""

import hashlib
import json
import os
from datetime import datetime

import numpy as np

from app.ml.models.statistical_models import ARIMAConfig, ARIMAModel, GARCHConfig, GARCHModel
from app.services.open_series import ROOT, SOURCES, parse


def audit(key, report):
    from app.ml.open_training import features

    folder = ROOT / key / report["sha256"]
    raw = (folder / "source.bin").read_bytes()
    if hashlib.sha256(raw).hexdigest() != report["sha256"]:
        raise ValueError("Source checksum mismatch")
    rows = parse(key, raw, datetime.fromisoformat(report["retrieved"]).date())
    return audit_matrix(folder, report, features(rows))


def audit_matrix(folder, report, fm):
    from catboost import CatBoostClassifier
    from lightgbm import Booster
    from xgboost import XGBClassifier

    x = np.array(fm.rows)
    split = len(x) - 1 - report["test_rows"]
    targets = (np.diff(fm.closes) > 0).astype(int)
    xgb = XGBClassifier(n_jobs=2)
    xgb.load_model(str(folder / "model.ubj"))
    cat = CatBoostClassifier()
    cat.load_model(str(folder / "model.cbm"))
    light = Booster(model_file=str(folder / "model.txt"))
    test = x[split:-1]
    preds = [xgb.predict_proba(test)[:, 1], light.predict(test, num_threads=2), cat.predict_proba(test)[:, 1]]
    with np.load(folder / "holdout.npz", allow_pickle=False) as saved:
        np.testing.assert_array_equal(saved["target"], fm.dates[split + 1 :])
        np.testing.assert_array_equal(saved["actual"], targets[split:])
        for name, p in zip(("xgboost", "lightgbm", "catboost"), preds, strict=True):
            np.testing.assert_allclose(saved[name], p, atol=1e-6)
        np.testing.assert_allclose(saved["mean_ensemble"], np.mean(preds, axis=0), atol=1e-6)
    returns = 100 * np.diff(np.log(fm.closes))
    folds = []
    for ids in np.array_split(np.arange(split, len(targets)), 5):
        cut = ids[0] - 1
        model = XGBClassifier(n_jobs=2, n_estimators=70, max_depth=3, learning_rate=0.04, random_state=42)
        model.fit(x[:cut], targets[:cut])
        p = model.predict_proba(x[ids])[:, 1]
        ar = ARIMAModel(ARIMAConfig(p=1, d=0, q=0))
        ar.fit(returns[:cut])
        mean, phi, _ = ar.result.params
        estimates = mean + phi * (returns[ids - 1] - mean)
        garch = GARCHModel(GARCHConfig())
        params = garch.fit(returns[:cut] / 100)["parameters"]
        variance = garch.forecast_variance()[0] * 10000
        errors = []
        for j in range(cut, ids[-1] + 1):
            shock = (returns[j] - params["mu"]) ** 2
            if j >= ids[0]:
                errors.append(abs(variance - shock))
            variance = params["omega"] + params["alpha[1]"] * shock + params["beta[1]"] * variance
        folds.append(
            {
                "first_target": fm.dates[ids[0] + 1],
                "last_target": fm.dates[ids[-1] + 1],
                "xgb_brier": float(np.mean((p - targets[ids]) ** 2)),
                "base_brier": float(np.mean((targets[:cut].mean() - targets[ids]) ** 2)),
                "ar_return_mae_pct": float(np.mean(abs(estimates - returns[ids]))),
                "zero_mae_pct": float(np.mean(abs(returns[ids]))),
                "garch_variance_mae_pct_squared": float(np.mean(errors)),
            }
        )
    return {
        "artifacts_replayed": True,
        "expanding_windows": folds,
        "xgb_brier_wins": sum(f["xgb_brier"] < f["base_brier"] for f in folds),
    }


def publish(reports):
    for key in SOURCES:
        reports[key]["audit"] = audit(key, reports[key])
        print(key, reports[key]["audit"]["xgb_brier_wins"], flush=True)
    temp = ROOT / "audited.tmp"
    temp.write_text(json.dumps(reports, indent=2, allow_nan=False), encoding="utf8")
    os.replace(temp, ROOT / "audited.json")


if __name__ == "__main__":
    publish(json.loads((ROOT / "latest.json").read_text(encoding="utf8")))
