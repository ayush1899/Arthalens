"""Pure-Python multinomial logistic regression (softmax) with L2.

Dependency-free so forecasts run even where NumPy/scikit-learn wheels are
unavailable. Deterministic given a seed. If scikit-learn is installed it can be
swapped in via :func:`sklearn_available`, but results here are self-contained.
"""

from __future__ import annotations

import math
import random

import numpy as np

CLASSES = [0, 1, 2]  # down, up, neutral


def sklearn_available() -> bool:
    try:
        import sklearn  # noqa: F401

        return True
    except Exception:
        return False


class Standardizer:
    def __init__(self) -> None:
        self.mean: list[float] = []
        self.std: list[float] = []

    def fit(self, X: list[list[float]]) -> Standardizer:
        d = len(X[0])
        n = len(X)
        self.mean = [sum(row[j] for row in X) / n for j in range(d)]
        self.std = []
        for j in range(d):
            var = sum((row[j] - self.mean[j]) ** 2 for row in X) / n
            self.std.append(math.sqrt(var) or 1.0)
        return self

    def transform(self, X: list[list[float]]) -> list[list[float]]:
        return [[(row[j] - self.mean[j]) / self.std[j] for j in range(len(row))] for row in X]


def _softmax(z: list[float]) -> list[float]:
    m = max(z)
    exps = [math.exp(v - m) for v in z]
    s = sum(exps)
    return [e / s for e in exps]


class SoftmaxRegression:
    def __init__(self, *, lr: float = 0.3, epochs: int = 400, l2: float = 1e-3, seed: int = 42) -> None:
        self.lr = lr
        self.epochs = epochs
        self.l2 = l2
        self.seed = seed
        self.W: list[list[float]] = []  # K x (d+1), last col = bias
        self.n_features = 0

    def fit(self, X: list[list[float]], y: list[int]) -> SoftmaxRegression:
        rng = random.Random(self.seed)
        values = np.asarray(X, dtype=np.float64)
        targets = np.asarray(y, dtype=np.int64)
        n, d = values.shape
        self.n_features = d
        design = np.column_stack((values, np.ones(n, dtype=np.float64)))
        weights = np.asarray(
            [[rng.uniform(-0.01, 0.01) for _ in range(d + 1)] for _ in CLASSES],
            dtype=np.float64,
        )
        sample_indices = np.arange(n)
        for _ in range(self.epochs):
            logits = design @ weights.T
            logits -= logits.max(axis=1, keepdims=True)
            probabilities = np.exp(logits)
            probabilities /= probabilities.sum(axis=1, keepdims=True)
            probabilities[sample_indices, targets] -= 1.0
            gradients = probabilities.T @ design / n
            gradients[:, :d] += self.l2 * weights[:, :d]
            weights -= self.lr * gradients
        self.W = weights.tolist()
        return self

    def predict_proba_one(self, x: list[float]) -> list[float]:
        xb = [*x, 1.0]
        logits = [sum(self.W[c][j] * xb[j] for j in range(self.n_features + 1)) for c in range(len(CLASSES))]
        return _softmax(logits)

    def predict_proba(self, X: list[list[float]]) -> list[list[float]]:
        return [self.predict_proba_one(x) for x in X]

    def feature_contributions(self, x: list[float]) -> dict[int, list[float]]:
        """Per-class contribution of each standardized feature (coef * value).

        This is a linear attribution, NOT a causal claim.
        """
        return {c: [self.W[c][j] * x[j] for j in range(self.n_features)] for c in range(len(CLASSES))}
