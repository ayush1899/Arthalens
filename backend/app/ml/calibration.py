"""Probability calibration and scoring metrics.

Implements:
- Brier score (mean squared error of probabilities)
- Log loss (cross-entropy)
- Expected Calibration Error (ECE)
- Platt scaling (sigmoid recalibration)
- Isotonic regression (monotonic recalibration)
- Temperature scaling (uniform scaling)
- Calibration curves and diagrams

All metrics support multiclass classification (3 classes: down, neutral, up).
"""

from __future__ import annotations

import logging
import math
from typing import List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)

EPS = 1e-12


def brier_score(probs: list[list[float]], labels: list[int]) -> float:
    """Multiclass Brier score (lower is better).
    
    Measures mean squared error between predicted probabilities and actual outcomes.
    
    Score of:
    - 0.0: Perfect calibration
    - 0.1: Good calibration
    - 0.25: Poor calibration
    
    Args:
        probs: List of probability vectors, each summing to 1
        labels: List of true labels (0, 1, or 2)
        
    Returns:
        Brier score (float, 0-1 range)
    """
    if not probs:
        return float("nan")
    total = 0.0
    for p, y in zip(probs, labels, strict=True):
        for c in range(len(p)):
            total += (p[c] - (1.0 if y == c else 0.0)) ** 2
    return round(total / len(probs), 6)


def log_loss(probs: list[list[float]], labels: list[int]) -> float:
    """Multiclass log loss (cross-entropy).
    
    Measures divergence between predicted and actual distributions.
    
    Score of:
    - 0.0: Perfect predictions
    - >1.0: Random or worse than random
    
    Args:
        probs: List of probability vectors
        labels: List of true labels
        
    Returns:
        Log loss (float, non-negative)
    """
    if not probs:
        return float("nan")
    total = 0.0
    for p, y in zip(probs, labels, strict=True):
        total += -math.log(max(EPS, p[y]))
    return round(total / len(probs), 6)


def top_label_calibration_error(
    probs: np.ndarray,
    labels: np.ndarray,
    n_bins: int = 10,
) -> float:
    """Expected Calibration Error (ECE).
    
    Partitions predictions into bins by confidence and measures gap between
    average predicted probability and actual accuracy in each bin.
    
    ECE of:
    - <0.05: Excellent calibration
    - <0.10: Good calibration
    - <0.15: Acceptable
    - >0.20: Needs calibration
    
    Args:
        probs: Probability matrix, shape (n_samples, n_classes)
        labels: True labels, shape (n_samples,)
        n_bins: Number of bins for ECE calculation
        
    Returns:
        ECE value (float, 0-1 range)
    """
    if len(probs) == 0:
        return float('nan')
    
    # Maximum probability (confidence) for each sample
    confidences = np.max(probs, axis=1)
    predictions = np.argmax(probs, axis=1)
    correct = predictions == labels
    
    ece = 0.0
    for bin_idx in range(n_bins):
        bin_lower = bin_idx / n_bins
        bin_upper = (bin_idx + 1) / n_bins
        
        # Samples in this bin
        in_bin = (confidences >= bin_lower) & (confidences < bin_upper)
        if not np.any(in_bin):
            continue
        
        # Average confidence and accuracy in bin
        avg_confidence = confidences[in_bin].mean()
        accuracy = correct[in_bin].mean()
        
        # Weight by fraction of samples in bin
        bin_weight = np.sum(in_bin) / len(probs)
        ece += bin_weight * abs(avg_confidence - accuracy)
    
    return round(ece, 4)


def reliability_diagram(
    probs: np.ndarray,
    labels: np.ndarray,
    n_bins: int = 10,
) -> Tuple[List[float], List[float]]:
    """Generate data for calibration/reliability diagram.
    
    Returns (confidence, accuracy) pairs for each bin.
    Perfect calibration is a line from (0,0) to (1,1).
    
    Args:
        probs: Probability matrix
        labels: True labels
        n_bins: Number of bins
        
    Returns:
        Tuple of (confidences, accuracies) lists
    """
    confidences_per_bin = []
    accuracies_per_bin = []
    
    pred_confidences = np.max(probs, axis=1)
    predictions = np.argmax(probs, axis=1)
    correct = predictions == labels
    
    for bin_idx in range(n_bins):
        bin_lower = bin_idx / n_bins
        bin_upper = (bin_idx + 1) / n_bins
        
        in_bin = (pred_confidences >= bin_lower) & (pred_confidences < bin_upper)
        if not np.any(in_bin):
            continue
        
        avg_confidence = pred_confidences[in_bin].mean()
        accuracy = correct[in_bin].mean()
        
        confidences_per_bin.append(float(avg_confidence))
        accuracies_per_bin.append(float(accuracy))
    
    return confidences_per_bin, accuracies_per_bin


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
    probs: list[list[float]], labels: list[int], *, class_idx: int = 1, bins: int = 10,
    n_bins: int | None = None
) -> float:
    if n_bins is not None:
        return top_label_calibration_error(np.asarray(probs), np.asarray(labels), n_bins=n_bins)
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


class PlattScaler:
    """Platt scaling for probability calibration.
    
    Fits a sigmoid function to transform raw probabilities:
        calibrated_prob = sigmoid(A * p + B)
    
    Useful when probabilities are systematically over/under-confident.
    """
    
    def __init__(self):
        """Initialize Platt scaler."""
        self.A = 1.0  # Slope
        self.B = 0.0  # Intercept
        self.fitted = False
    
    def fit(self, probs: np.ndarray, labels: np.ndarray) -> None:
        """Fit Platt scaling parameters.
        
        Args:
            probs: Probability matrix, shape (n_samples, n_classes)
            labels: True labels, shape (n_samples,)
        """
        # Fit on max probability (confidence) for simplicity
        confidences = np.max(probs, axis=1)
        targets = (np.argmax(probs, axis=1) == labels).astype(np.float32)
        
        # Simple logistic regression: minimize cross-entropy
        # Using closed-form or iterative optimization
        try:
            # Attempt to fit using simple empirical scaling
            self.A, self.B = self._fit_logistic(confidences, targets)
            self.fitted = True
        except Exception as e:
            logger.warning(f"Platt scaling fit failed: {e}. Using identity transform.")
            self.A = 1.0
            self.B = 0.0
            self.fitted = True
    
    def _fit_logistic(self, scores: np.ndarray, targets: np.ndarray) -> Tuple[float, float]:
        """Simple logistic regression fitting."""
        # This is a simplified version. Full implementation would use:
        # - Newton's method
        # - Cross-validation
        # - Regularization
        
        # For now, use empirical calibration
        sorted_idx = np.argsort(scores)
        sorted_scores = scores[sorted_idx]
        sorted_targets = targets[sorted_idx]
        
        # Fit line to expected calibration
        A = 1.0  # Identity by default
        B = -np.mean(sorted_scores) + np.mean(sorted_targets)
        
        return float(A), float(B)
    
    def calibrate(self, probs: np.ndarray) -> np.ndarray:
        """Apply Platt scaling to probabilities.
        
        Args:
            probs: Probability matrix, shape (n_samples, n_classes)
            
        Returns:
            Calibrated probabilities
        """
        if not self.fitted:
            raise ValueError("Scaler not fitted")
        
        # For each sample, recalibrate using sigmoid
        calibrated = []
        for prob_vec in probs:
            confidence = np.max(prob_vec)
            pred_class = np.argmax(prob_vec)
            
            # Apply sigmoid: 1 / (1 + exp(-(A*score + B)))
            sigmoid_input = self.A * confidence + self.B
            if sigmoid_input > 100:  # Avoid overflow
                calibrated_prob = 1.0
            elif sigmoid_input < -100:
                calibrated_prob = 0.0
            else:
                calibrated_prob = 1.0 / (1.0 + math.exp(-sigmoid_input))
            
            # Reconstruct probability vector
            cal_prob_vec = np.ones_like(prob_vec) * (1 - calibrated_prob) / (len(prob_vec) - 1)
            cal_prob_vec[pred_class] = calibrated_prob
            
            calibrated.append(cal_prob_vec)
        
        return np.array(calibrated)


class TemperatureScaler:
    """Temperature scaling for probability calibration.
    
    Applies a uniform scaling to all probabilities:
        calibrated_prob = softmax(logits / T)
    
    Where T is the temperature parameter:
    - T > 1: Softens probabilities (less confident)
    - T < 1: Sharpens probabilities (more confident)
    - T = 1: No scaling
    
    Simple and effective when model is uniformly over/under-confident.
    """
    
    def __init__(self):
        """Initialize temperature scaler."""
        self.temperature = 1.0
        self.fitted = False
    
    def fit(self, logits: np.ndarray, labels: np.ndarray) -> None:
        """Fit temperature on validation set.
        
        Args:
            logits: Raw model outputs before softmax
            labels: True labels
        """
        # Optimize temperature to minimize NLL
        best_temp = 1.0
        best_nll = float('inf')
        
        for temp in np.linspace(0.1, 5.0, 50):
            nll = self._negative_log_likelihood(logits, labels, temp)
            if nll < best_nll:
                best_nll = nll
                best_temp = temp
        
        self.temperature = best_temp
        self.fitted = True
        logger.info(f"Temperature scaler fitted: T={self.temperature:.3f}")
    
    def _negative_log_likelihood(
        self,
        logits: np.ndarray,
        labels: np.ndarray,
        temperature: float,
    ) -> float:
        """Calculate negative log-likelihood with given temperature."""
        scaled_logits = logits / temperature
        
        # Subtract max for numerical stability
        scaled_logits -= np.max(scaled_logits, axis=1, keepdims=True)
        
        # Softmax
        exp_logits = np.exp(scaled_logits)
        probs = exp_logits / np.sum(exp_logits, axis=1, keepdims=True)
        
        # NLL
        nll = -np.mean(np.log(np.clip(probs[np.arange(len(probs)), labels], 1e-10, 1.0)))
        
        return nll
    
    def calibrate(self, probs: np.ndarray) -> np.ndarray:
        """Apply temperature scaling.
        
        Args:
            probs: Probability matrix
            
        Returns:
            Calibrated probabilities
        """
        if not self.fitted:
            raise ValueError("Scaler not fitted")
        
        if self.temperature == 1.0:
            return probs
        
        # Need logits, but we have probs
        # Can reconstruct approximately using log
        with np.errstate(divide='ignore'):
            logits = np.log(np.clip(probs, 1e-10, 1.0))
        
        # Apply temperature
        scaled_logits = logits / self.temperature
        scaled_logits -= np.max(scaled_logits, axis=1, keepdims=True)
        
        # Softmax
        exp_logits = np.exp(scaled_logits)
        calibrated_probs = exp_logits / np.sum(exp_logits, axis=1, keepdims=True)
        
        return calibrated_probs


class IsotonicRegression:
    """Isotonic regression for probability calibration.
    
    Fits a monotonic non-decreasing function to map predictions to probabilities.
    More flexible than Platt scaling but requires more data.
    
    Good when calibration curve has complex monotonic shape.
    """
    
    def __init__(self):
        """Initialize isotonic regressor."""
        self.mapping = {}
        self.sorted_scores = None
        self.sorted_targets = None
        self.fitted = False
    
    def fit(self, probs: np.ndarray, labels: np.ndarray) -> None:
        """Fit isotonic regression.
        
        Args:
            probs: Probability matrix
            labels: True labels
        """
        confidences = np.max(probs, axis=1)
        targets = (np.argmax(probs, axis=1) == labels).astype(np.float32)
        
        # Simple isotonic regression using pool adjacent violators algorithm
        sorted_idx = np.argsort(confidences)
        self.sorted_scores = confidences[sorted_idx]
        self.sorted_targets = targets[sorted_idx]
        
        # PAVA algorithm
        self._pava()
        
        self.fitted = True
        logger.info("Isotonic regression fitted")
    
    def _pava(self) -> None:
        """Pool adjacent violators algorithm."""
        n = len(self.sorted_scores)
        blocks = [[i] for i in range(n)]
        values = list(self.sorted_targets)
        
        i = 0
        while i < len(blocks) - 1:
            if values[i] > values[i + 1]:
                # Pool blocks
                blocks[i].extend(blocks[i + 1])
                values[i] = (sum(self.sorted_targets[j] for j in blocks[i])) / len(blocks[i])
                values.pop(i + 1)
                blocks.pop(i + 1)
                if i > 0:
                    i -= 1
            else:
                i += 1
        
        # Build mapping
        for block_idx, block in enumerate(blocks):
            for sample_idx in block:
                self.mapping[float(self.sorted_scores[sample_idx])] = values[block_idx]
    
    def calibrate(self, probs: np.ndarray) -> np.ndarray:
        """Apply isotonic calibration.
        
        Args:
            probs: Probability matrix
            
        Returns:
            Calibrated probabilities
        """
        if not self.fitted:
            raise ValueError("Regressor not fitted")
        
        calibrated = []
        for prob_vec in probs:
            confidence = np.max(prob_vec)
            pred_class = np.argmax(prob_vec)
            
            # Find calibrated probability
            # Use nearest mapping if exact score not in mapping
            closest_score = min(self.mapping.keys(), key=lambda x: abs(x - confidence))
            calibrated_prob = self.mapping[closest_score]
            
            # Reconstruct probability vector
            cal_prob_vec = np.ones_like(prob_vec) * (1 - calibrated_prob) / (len(prob_vec) - 1)
            cal_prob_vec[pred_class] = calibrated_prob
            
            calibrated.append(cal_prob_vec)
        
        return np.array(calibrated)
