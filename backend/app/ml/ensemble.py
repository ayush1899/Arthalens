"""Time-ordered calibrated XGBoost direction model."""

from __future__ import annotations

import numpy as np
from sklearn.base import clone
from sklearn.isotonic import IsotonicRegression
from sklearn.model_selection import TimeSeriesSplit
from xgboost import DMatrix, XGBClassifier

from app.core.logging import get_logger

log = get_logger("forecast-model")


class CalibratedEnsemble:
    def __init__(self, *, seed: int = 42, horizon: int = 1) -> None:
        if horizon < 1:
            raise ValueError("positive label horizon required")
        self.horizon = horizon
        self.seed = seed
        self.model: XGBClassifier | None = None
        self.classes_: list[int] = []
        self.calibrators: list[IsotonicRegression] = []
        self.is_calibrated = False
        self.models: dict[str, object] = {}
        self.model_weights: dict[str, float] = {}
        self.model_metrics: dict[str, dict[str, float]] = {}

    def _new_classifier(self, class_count: int) -> XGBClassifier:
        return XGBClassifier(
            n_estimators=220,
            max_depth=4,
            learning_rate=0.035,
            subsample=0.85,
            colsample_bytree=0.85,
            min_child_weight=5,
            reg_alpha=0.1,
            reg_lambda=1.5,
            objective="multi:softprob",
            num_class=class_count,
            eval_metric="mlogloss",
            random_state=self.seed,
            n_jobs=1,
        )

    def fit(self, X: list[list[float]], y: list[int]) -> CalibratedEnsemble:
        self.is_calibrated = False
        self.calibrators = []
        self.model_metrics = {}
        self.classes_ = sorted(set(y))
        if len(self.classes_) < 2:
            raise ValueError("ensemble requires at least two observed classes")
        class_indices = {label: index for index, label in enumerate(self.classes_)}
        encoded_y = [class_indices[label] for label in y]
        self.model = self._new_classifier(len(self.classes_))
        self.model.fit(X, encoded_y)
        self.models = {"xgboost": self.model}
        try:
            from lightgbm import LGBMClassifier

            candidate = LGBMClassifier(n_estimators=220, max_depth=4, learning_rate=.035,
                                       verbosity=-1, random_state=self.seed, n_jobs=1,
                                       objective="multiclass", num_class=len(self.classes_))
            candidate.fit(X, encoded_y)
            self.models["lightgbm"] = candidate
        except ImportError:
            log.warning("optional_model_unavailable", model="lightgbm")
        try:
            from catboost import CatBoostClassifier

            candidate = CatBoostClassifier(allow_writing_files=False, iterations=220, depth=4, learning_rate=.035,
                                           verbose=False, random_seed=self.seed, thread_count=1,
                                           loss_function="MultiClass")
            candidate.fit(X, encoded_y)
            self.models["catboost"] = candidate
        except ImportError:
            log.warning("optional_model_unavailable", model="catboost")
        except (ValueError, RuntimeError) as exc:
            log.warning("optional_model_fit_failed", model="catboost", reason=str(exc)[:200])
        self.model_weights = {name: 1.0 / len(self.models) for name in self.models}

        folds = min(3, min(y.count(label) for label in self.classes_))
        if folds < 2 or len(X) <= folds:
            log.warning("forecast_calibration_unavailable", reason="insufficient_ordered_calibration_samples")
            return self

        # Only use weights learned before the final calibration window.
        if len(X) - folds * (len(X) // (folds + 1)) <= self.horizon:
            return self
        splitter = TimeSeriesSplit(n_splits=folds, gap=self.horizon)
        windows = list(splitter.split(X))
        classes = len(self.classes_)
        targets = np.eye(classes)[encoded_y]
        errors = {name: [] for name in self.models}
        for train, valid in windows[:-1]:
            # Weight-selection outcomes must mature before calibration starts.
            valid = valid[valid + self.horizon < windows[-1][1][0]]
            if not len(valid) or len(set(y[i] for i in train)) != classes:
                continue
            for name, estimator in self.models.items():
                model = clone(estimator)
                model.fit([X[i] for i in train], [encoded_y[i] for i in train])
                scores = model.predict_proba([X[i] for i in valid])
                errors[name].extend(np.sum((scores - targets[valid]) ** 2, axis=1))
        if all(errors.values()):
            means = {name: float(np.mean(values)) for name, values in errors.items()}
            inverse = {name: 1 / max(value, 1e-6) for name, value in means.items()}
            total = sum(inverse.values())
            self.model_weights = {name: value / total for name, value in inverse.items()}
            self.model_metrics = {
                name: {"training_calibration_brier": value} for name, value in means.items()
            }

        train, valid = windows[-1]
        if any(len(set(y[i] for i in indices)) != classes for indices in (train, valid)):
            return self
        mixture = np.zeros((len(valid), classes))
        for name, estimator in self.models.items():
            model = clone(estimator)
            model.fit([X[i] for i in train], [encoded_y[i] for i in train])
            mixture += self.model_weights[name] * model.predict_proba([X[i] for i in valid])
        self.calibrators = [
            IsotonicRegression(out_of_bounds="clip").fit(mixture[:, k], targets[valid, k])
            for k in range(classes)
        ]
        self.is_calibrated = True
        return self

    def predict_proba_one(self, x: list[float]) -> list[float]:
        if self.model is None:
            raise RuntimeError("model not fitted")
        raw = [0.0] * len(self.classes_)
        for name, estimator in self.models.items():
            prediction = estimator.predict_proba([x])[0]
            weight = self.model_weights.get(name, 0.0)
            for index, probability in enumerate(prediction):
                class_label = estimator.classes_[index]
                if int(class_label) < len(raw):
                    raw[int(class_label)] += float(probability) * weight
        if self.is_calibrated:
            raw = [
                float(calibrator.predict([probability])[0])
                for calibrator, probability in zip(self.calibrators, raw, strict=True)
            ]
        output = [0.0, 0.0, 0.0]
        for class_label, probability in zip(self.classes_, raw, strict=True):
            if class_label in (0, 1, 2):
                output[class_label] = float(probability)
        total = sum(output)
        if total == 0:
            return [1 / 3, 1 / 3, 1 / 3]
        return [probability / total for probability in output]

    def feature_contributions(self, x: list[float]) -> dict[int, list[float]]:
        if self.model is None:
            raise RuntimeError("model not fitted")
        try:
            raw_contributions = self.model.get_booster().predict(DMatrix([x]), pred_contribs=True)[0]
            contributions = {
                class_label: [float(value) for value in raw_contributions[class_index, : len(x)]]
                for class_index, class_label in enumerate(self.classes_)
            }
        except (ValueError, IndexError):
            contributions = {label: [0.0] * len(x) for label in self.classes_}
        return {class_label: contributions.get(class_label, [0.0] * len(x)) for class_label in (0, 1, 2)}
