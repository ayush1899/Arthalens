"""Walk-forward backtesting with leakage guards and reproducibility.

- Time-ordered expanding-window splits (no shuffling).
- The last ``horizon`` rows of every training window are dropped because their
  labels depend on future bars (prevents target leakage).
- Deterministic given (data, seed): a config hash + seed make runs reproducible.
"""

from __future__ import annotations

import hashlib
import json
from typing import cast

from app.ml import baselines, calibration
from app.ml.features import FeatureMatrix, make_labels
from app.ml.logreg import SoftmaxRegression, Standardizer
from app.ml.ensemble import CalibratedEnsemble


def config_hash(config: dict) -> str:
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:16]


def walk_forward(
    fm: FeatureMatrix,
    *,
    horizon: int,
    neutral_band: float,
    n_splits: int = 5,
    min_train: int = 60,
    seed: int = 42,
    label_values: list[int | None] | None = None,
) -> dict:
    """Return OOS predictions + metrics for the model and every baseline."""
    labels = label_values if label_values is not None else make_labels(fm.closes, horizon, neutral_band)
    if len(labels) != len(fm.rows):
        raise ValueError("labels must align with feature rows")
    # usable rows: those with a known (non-None) label
    usable = [i for i, y in enumerate(labels) if y is not None]
    if len(usable) < min_train + n_splits:
        return {"status": "insufficient_data", "n_usable": len(usable)}

    start = usable[min_train]
    end = usable[-1]
    fold_size = max(1, (end - start) // n_splits)

    model_probs: list[list[float]] = []
    oos_labels: list[int] = []
    bh_probs: list[list[float]] = []
    nc_probs: list[list[float]] = []
    hf_probs: list[list[float]] = []
    ma_probs: list[list[float]] = []
    champion_probs: list[list[float]] = []
    fwd_returns: list[float] = []

    split_point = start
    while split_point < end:
        test_lo = split_point
        test_hi = min(end, split_point + fold_size)
        # training rows: labelled AND strictly before test window start, and whose
        # label horizon does not peek into the test window
        train_idx = [i for i in usable if i < test_lo and (i + horizon) < test_lo]
        if len(train_idx) < min_train:
            split_point = test_hi
            continue

        X_train = [fm.rows[i] for i in train_idx]
        y_train = cast(list[int], [labels[i] for i in train_idx])

        champion = CalibratedEnsemble(seed=seed, horizon=horizon).fit(X_train, y_train) if len(set(y_train)) > 1 else None

        scaler = Standardizer().fit(X_train)
        Xs = scaler.transform(X_train)
        model = SoftmaxRegression(seed=seed).fit(Xs, y_train)

        hist_freq = baselines.historical_frequency_proba(y_train)

        for i in range(test_lo, test_hi):
            if labels[i] is None:
                continue
            xs = scaler.transform([fm.rows[i]])[0]
            model_probs.append(model.predict_proba_one(xs))
            if champion is None:
                champion_probs.append(baselines.historical_frequency_proba(y_train))
            else:
                champion_probs.append(champion.predict_proba_one(fm.rows[i]))
            oos_labels.append(labels[i])  # type: ignore[arg-type]
            bh_probs.append(baselines.buy_and_hold_proba())
            nc_probs.append(baselines.no_change_proba())
            hf_probs.append(hist_freq)
            # moving-average baseline: feature sma_gap sign as proxy
            sma_gap = fm.rows[i][3]
            ma_probs.append(baselines.moving_average_proba(1.0 + sma_gap, 1.0))
            fwd_returns.append(fm.closes[i + horizon] / fm.closes[i] - 1.0)
        split_point = test_hi

    if not oos_labels:
        return {"status": "insufficient_data", "n_usable": len(usable)}

    def _metrics(probs: list[list[float]]) -> dict:
        return {
            "brier": calibration.brier_score(probs, oos_labels),
            "log_loss": calibration.log_loss(probs, oos_labels),
            "directional_accuracy": calibration.directional_accuracy(probs, oos_labels),
            "ece_up": calibration.expected_calibration_error(probs, oos_labels, class_idx=1),
        }

    return {
        "status": "ok",
        "n_oos": len(oos_labels),
        "horizon": horizon,
        "neutral_band": neutral_band,
        "seed": seed,
        "model": _metrics(model_probs),
        "xgboost_lightgbm_catboost": _metrics(champion_probs),
        "baselines": {
            "buy_and_hold": _metrics(bh_probs),
            "no_change": _metrics(nc_probs),
            "historical_frequency": _metrics(hf_probs),
            "moving_average": _metrics(ma_probs),
        },
        "reliability_curve": calibration.reliability_curve(model_probs, oos_labels, class_idx=1),
    }


def beats_baselines(result: dict) -> bool:
    """True if the model has lower (better) log loss than every baseline OOS."""
    if result.get("status") != "ok":
        return False
    model_ll = result.get("xgboost_lightgbm_catboost", result["model"])["log_loss"]
    return all(model_ll <= b["log_loss"] for b in result["baselines"].values())
