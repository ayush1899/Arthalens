"""Calibrated open-source gradient-boosted forecasting ensemble."""

from __future__ import annotations

from sklearn.calibration import CalibratedClassifierCV
from xgboost import XGBClassifier


class CalibratedEnsemble:
    def __init__(self, *, seed: int = 42) -> None:
        self.seed = seed
        self.model = None
        self.classes_: list[int] = []

    def fit(self, X: list[list[float]], y: list[int]) -> CalibratedEnsemble:
        classes = sorted(set(y))
        if len(classes) < 2:
            raise ValueError("ensemble requires at least two observed classes")
        self.classes_ = classes
        base = XGBClassifier(
            n_estimators=220,
            max_depth=4,
            learning_rate=0.035,
            subsample=0.85,
            colsample_bytree=0.85,
            min_child_weight=5,
            reg_alpha=0.1,
            reg_lambda=1.5,
            objective="multi:softprob",
            num_class=3,
            eval_metric="mlogloss",
            random_state=self.seed,
            n_jobs=-1,
        )
        try:
            folds = min(3, min(y.count(cls) for cls in classes))
            if folds < 2:
                raise ValueError("insufficient class samples")
            self.model = CalibratedClassifierCV(base, method="isotonic", cv=folds)
            self.model.fit(X, y)
        except Exception:
            base.fit(X, y)
            self.model = base
        return self

    def predict_proba_one(self, x: list[float]) -> list[float]:
        if self.model is None:
            raise RuntimeError("model not fitted")
        raw = self.model.predict_proba([x])[0].tolist()
        classes = list(getattr(self.model, "classes_", self.classes_))
        out = [0.0, 0.0, 0.0]
        for cls, probability in zip(classes, raw, strict=True):
            cls_index = int(cls)
            if cls_index in (0, 1, 2):
                out[cls_index] = float(probability)
        total = sum(out)
        if total == 0:
            return [1 / 3, 1 / 3, 1 / 3]
        return [probability / total for probability in out]

    def feature_contributions(self, x: list[float]) -> dict[int, list[float]]:
        base = getattr(self.model, "estimator", None)
        if base is None:
            calibrated = getattr(self.model, "calibrated_classifiers_", None)
            if calibrated:
                base = getattr(calibrated[0], "estimator", None)
        importances = getattr(base, "feature_importances_", None)
        if importances is None:
            importances = [0.0] * len(x)
        values = importances.tolist() if hasattr(importances, "tolist") else list(importances)
        return {
            0: [-value * x[i] for i, value in enumerate(values)],
            1: [value * x[i] for i, value in enumerate(values)],
            2: [0.0 for _ in x],
        }
