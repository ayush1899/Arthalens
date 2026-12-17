"""Probability calibration and scoring metrics."""

from __future__ import annotations

import math

EPS = 1e-12


def brier_score(probs: list[list[float]], labels: list[int]) -> float:
    """Multiclass Brier score (lower is better)."""
    if not probs:
        return float("nan")
    total = 0.0
    for p, y in zip(probs, labels, strict=True):
        for c in range(len(p)):
            total += (p[c] - (1.0 if y == c else 0.0)) ** 2
    return round(total / len(probs), 6)


def log_loss(probs: list[list[float]], labels: list[int]) -> float:
    if not probs:
        return float("nan")
    total = 0.0
    for p, y in zip(probs, labels, strict=True):
        total += -math.log(max(EPS, p[y]))
    return round(total / len(probs), 6)


def directional_accuracy(probs: list[list[float]], labels: list[int]) -> float:
    """Accuracy on up/down calls (neutral predictions/labels excluded)."""
    correct, total = 0, 0
    for p, y in zip(probs, labels, strict=True):
        pred = p.index(max(p))
        if pred == 2 or y == 2:
            continue
        total += 1
        if pred == y:
            correct += 1
    return round(correct / total, 6) if total else float("nan")


def reliability_curve(probs: list[list[float]], labels: list[int], *, class_idx: int = 1, bins: int = 10) -> list[dict]:
    """Reliability (calibration) curve for one class (default 'up')."""
    buckets: list[list[tuple[float, int]]] = [[] for _ in range(bins)]
    for p, y in zip(probs, labels, strict=True):
        pc = p[class_idx]
        b = min(bins - 1, int(pc * bins))
        buckets[b].append((pc, 1 if y == class_idx else 0))
    curve = []
    for b in range(bins):
        if not buckets[b]:
            continue
        mean_pred = sum(x for x, _ in buckets[b]) / len(buckets[b])
        frac_pos = sum(h for _, h in buckets[b]) / len(buckets[b])
        curve.append(
            {
                "bin": b,
                "mean_predicted": round(mean_pred, 4),
                "observed_frequency": round(frac_pos, 4),
                "count": len(buckets[b]),
            }
        )
    return curve


def expected_calibration_error(
    probs: list[list[float]], labels: list[int], *, class_idx: int = 1, bins: int = 10
) -> float:
    curve = reliability_curve(probs, labels, class_idx=class_idx, bins=bins)
    n = len(probs)
    if n == 0 or not curve:
        return float("nan")
    ece = sum((row["count"] / n) * abs(row["mean_predicted"] - row["observed_frequency"]) for row in curve)
    return round(ece, 6)


def mae_rmse(predicted: list[float], actual: list[float]) -> tuple[float, float]:
    if not predicted:
        return float("nan"), float("nan")
    n = len(predicted)
    mae = sum(abs(p - a) for p, a in zip(predicted, actual, strict=True)) / n
    rmse = math.sqrt(sum((p - a) ** 2 for p, a in zip(predicted, actual, strict=True)) / n)
    return round(mae, 6), round(rmse, 6)
