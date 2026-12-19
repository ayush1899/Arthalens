"""Time-ordered calibrated XGBoost direction model."""

from __future__ import annotations

from sklearn.isotonic import IsotonicRegression
from sklearn.model_selection import TimeSeriesSplit
from xgboost import DMatrix, XGBClassifier

from app.core.logging import get_logger

log = get_logger("forecast-model")


class CalibratedEnsemble:
    def __init__(self, *, seed: int = 42) -> None:
        self.seed = seed
        self.model: XGBClassifier | None = None
        self.classes_: list[int] = []
        self.calibrators: list[IsotonicRegression] = []
        self.is_calibrated = False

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
        self.classes_ = sorted(set(y))
        if len(self.classes_) < 2:
            raise ValueError("ensemble requires at least two observed classes")
        class_indices = {label: index for index, label in enumerate(self.classes_)}
        encoded_y = [class_indices[label] for label in y]
        self.model = self._new_classifier(len(self.classes_))
        self.model.fit(X, encoded_y)

        folds = min(3, min(y.count(label) for label in self.classes_))
        if folds < 2 or len(X) <= folds:
            log.warning("forecast_calibration_unavailable", reason="insufficient_ordered_calibration_samples")
            return self

        calibration_scores: list[list[float]] = [[] for _ in self.classes_]
        calibration_labels: list[list[int]] = [[] for _ in self.classes_]
        splitter = TimeSeriesSplit(n_splits=folds)
        for train_indices, validation_indices in splitter.split(X):
            train_labels = [encoded_y[index] for index in train_indices]
            if set(train_labels) != set(range(len(self.classes_))):
                continue
            fold_model = self._new_classifier(len(self.classes_))
            fold_model.fit(
                [X[index] for index in train_indices],
                train_labels,
            )
            predictions = fold_model.predict_proba([X[index] for index in validation_indices])
            for prediction, index in zip(predictions, validation_indices, strict=True):
                target = encoded_y[index]
                for class_index, probability in enumerate(prediction):
                    calibration_scores[class_index].append(float(probability))
                    calibration_labels[class_index].append(int(target == class_index))

        if not calibration_scores[0]:
            log.warning("forecast_calibration_unavailable", reason="ordered_folds_missing_training_classes")
            return self

        try:
            self.calibrators = [
                IsotonicRegression(out_of_bounds="clip").fit(scores, labels)
                for scores, labels in zip(calibration_scores, calibration_labels, strict=True)
            ]
        except ValueError as exc:
            log.warning("forecast_calibration_unavailable", error=str(exc))
            return self
        self.is_calibrated = True
        return self

    def predict_proba_one(self, x: list[float]) -> list[float]:
        if self.model is None:
            raise RuntimeError("model not fitted")
        raw = self.model.predict_proba([x])[0].tolist()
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
        raw_contributions = self.model.get_booster().predict(DMatrix([x]), pred_contribs=True)[0]
        contributions = {
            class_label: [float(value) for value in raw_contributions[class_index, : len(x)]]
            for class_index, class_label in enumerate(self.classes_)
        }
        return {class_label: contributions.get(class_label, [0.0] * len(x)) for class_label in (0, 1, 2)}
