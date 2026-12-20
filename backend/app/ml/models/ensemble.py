"""Ensemble learning framework combining multiple diverse models."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger(__name__)


@dataclass
class ModelPrediction:
    """Single model prediction output."""

    signal: str  # 'bullish', 'bearish', 'neutral', 'abstain'
    probability: float  # 0-1
    score: float  # -1 to 1
    confidence: float  # 0-1
    metadata: Dict[str, Any]


@dataclass
class EnsembleConfig:
    """Ensemble configuration."""

    method: str = 'weighted_average'  # weighted_average, stacking, blending
    weight_type: str = 'equal'  # equal, performance, regime_adaptive
    min_models: int = 3
    normalize: bool = True
    regime_aware: bool = False


class ModelEnsemble:
    """Intelligent ensemble combining multiple models.

    Supports:
    - Weighted averaging
    - Stacking (meta-learner)
    - Blending
    - Regime-dependent weighting
    - Mixture of experts
    """

    def __init__(self, config: EnsembleConfig):
        """Initialize ensemble.

        Args:
            config: Ensemble configuration
        """
        self.config = config
        self.models: Dict[str, Callable] = {}
        self.weights: Dict[str, float] = {}
        self.performance_history: Dict[str, List[float]] = {}
        self.regime_weights: Dict[str, Dict[str, float]] = {}

    def register_model(self, name: str, model_fn: Callable) -> None:
        """Register a model in the ensemble.

        Args:
            name: Model identifier
            model_fn: Callable that returns ModelPrediction
        """
        self.models[name] = model_fn
        self.weights[name] = 1.0 / len(self.models)
        self.performance_history[name] = []
        logger.info(f"Registered model: {name}")

    def update_model_weight(
        self, name: str, weight: float, regime: Optional[str] = None
    ) -> None:
        """Update model weight (performance-based or manual).

        Args:
            name: Model identifier
            weight: New weight (normalized later)
            regime: Optional market regime for regime-aware weighting
        """
        if name not in self.models:
            logger.warning(f"Model {name} not registered")
            return

        if regime:
            if regime not in self.regime_weights:
                self.regime_weights[regime] = {}
            self.regime_weights[regime][name] = weight
        else:
            self.weights[name] = weight

        # Renormalize weights
        self._normalize_weights()

    def update_performance(self, name: str, accuracy: float) -> None:
        """Update model performance history.

        Args:
            name: Model identifier
            accuracy: Measured accuracy (0-1)
        """
        if name not in self.models:
            return

        self.performance_history[name].append(accuracy)

        # Update weight based on recent performance if enabled
        if self.config.weight_type == 'performance':
            recent_accuracy = np.mean(
                self.performance_history[name][-20:]
            )  # Last 20 evaluations
            # Weight proportional to accuracy
            self.weights[name] = max(0.1, recent_accuracy)

        self._normalize_weights()

    def _normalize_weights(self) -> None:
        """Normalize weights to sum to 1.0."""
        if not self.weights:
            return

        total = sum(self.weights.values())
        if total > 0:
            for name in self.weights:
                self.weights[name] /= total

    def predict(self, features: Dict[str, Any], regime: Optional[str] = None) -> dict:
        """Generate ensemble prediction.

        Args:
            features: Feature dictionary for all models
            regime: Current market regime (optional)

        Returns:
            Ensemble prediction with aggregation
        """
        if len(self.models) < self.config.min_models:
            return {
                'signal': 'insufficient_confidence',
                'probability': 0.33,
                'ensemble_score': 0.0,
                'model_count': len(self.models),
                'agreement': 0.0,
            }

        # Get individual predictions
        predictions: Dict[str, ModelPrediction] = {}
        for name, model_fn in self.models.items():
            try:
                pred = model_fn(features)
                predictions[name] = pred
            except Exception as e:
                logger.warning(f"Model {name} prediction failed: {e}")
                continue

        if not predictions:
            return {
                'signal': 'insufficient_confidence',
                'probability': 0.33,
                'ensemble_score': 0.0,
                'model_count': 0,
                'agreement': 0.0,
            }

        # Get weights for this prediction
        weights = self._get_active_weights(regime, predictions.keys())

        # Aggregate predictions
        ensemble_result = self._aggregate_predictions(
            predictions, weights, regime
        )

        ensemble_result['model_count'] = len(predictions)
        ensemble_result['method'] = self.config.method

        return ensemble_result

    def _get_active_weights(
        self, regime: Optional[str], active_models: set
    ) -> Dict[str, float]:
        """Get weights for current regime and active models.

        Args:
            regime: Current market regime
            active_models: Models that produced predictions

        Returns:
            Normalized weights for active models
        """
        if regime and regime in self.regime_weights:
            # Use regime-specific weights
            regime_w = self.regime_weights[regime]
            weights = {m: regime_w.get(m, 1.0) for m in active_models}
        else:
            # Use default weights
            weights = {m: self.weights.get(m, 1.0) for m in active_models}

        # Normalize
        total = sum(weights.values())
        if total > 0:
            weights = {m: w / total for m, w in weights.items()}

        return weights

    def _aggregate_predictions(
        self,
        predictions: Dict[str, ModelPrediction],
        weights: Dict[str, float],
        regime: Optional[str],
    ) -> dict:
        """Aggregate individual model predictions.

        Args:
            predictions: Dictionary of model predictions
            weights: Model weights for aggregation
            regime: Market regime (for metadata)

        Returns:
            Aggregated ensemble prediction
        """
        if self.config.method == 'weighted_average':
            return self._weighted_average(predictions, weights, regime)
        elif self.config.method == 'stacking':
            return self._stacking(predictions, weights, regime)
        elif self.config.method == 'voting':
            return self._voting(predictions, regime)
        else:
            return self._weighted_average(predictions, weights, regime)

    def _weighted_average(
        self,
        predictions: Dict[str, ModelPrediction],
        weights: Dict[str, float],
        regime: Optional[str],
    ) -> dict:
        """Weighted average ensemble.

        Args:
            predictions: Model predictions
            weights: Model weights
            regime: Market regime

        Returns:
            Aggregated prediction
        """
        # Convert signals to scores: bullish=1, neutral=0, bearish=-1
        scores = []
        probs_up = []
        probs_down = []

        for name, pred in predictions.items():
            weight = weights.get(name, 1.0)

            if pred.signal == 'bullish_research_signal':
                score = 1.0
                prob_up = pred.probability
            elif pred.signal == 'bearish_research_signal':
                score = -1.0
                prob_up = 1.0 - pred.probability
            else:
                score = 0.0
                prob_up = 0.5

            scores.append(score * weight)
            probs_up.append(prob_up * weight)
            probs_down.append((1.0 - prob_up) * weight)

        ensemble_score = np.mean(scores) if scores else 0.0
        ensemble_prob_up = np.mean(probs_up) if probs_up else 0.5
        ensemble_prob_down = np.mean(probs_down) if probs_down else 0.5

        # Determine ensemble signal
        neutral_threshold = 0.1
        if abs(ensemble_score) < neutral_threshold:
            signal = 'neutral'
            prob = 0.33
        elif ensemble_score > 0:
            signal = 'bullish_research_signal'
            prob = ensemble_prob_up
        else:
            signal = 'bearish_research_signal'
            prob = ensemble_prob_down

        # Calculate model agreement
        bullish_count = sum(
            1 for p in predictions.values()
            if p.signal == 'bullish_research_signal'
        )
        bearish_count = sum(
            1 for p in predictions.values()
            if p.signal == 'bearish_research_signal'
        )
        agreement = max(bullish_count, bearish_count) / len(predictions)

        return {
            'signal': signal,
            'probability': prob,
            'ensemble_score': ensemble_score,
            'agreement': agreement,
            'prob_up': ensemble_prob_up,
            'prob_down': ensemble_prob_down,
            'predictions': {
                name: {
                    'signal': pred.signal,
                    'probability': pred.probability,
                    'score': pred.score,
                }
                for name, pred in predictions.items()
            },
            'regime': regime,
        }

    def _stacking(
        self,
        predictions: Dict[str, ModelPrediction],
        weights: Dict[str, float],
        regime: Optional[str],
    ) -> dict:
        """Stacking ensemble (meta-learner on base predictions).

        Args:
            predictions: Base model predictions
            weights: Model weights
            regime: Market regime

        Returns:
            Aggregated prediction
        """
        # For stacking, we'd normally train a meta-learner
        # For now, use weighted combination with learned feature importance
        base_scores = np.array([pred.score for pred in predictions.values()])
        base_weights = np.array([weights[name] for name in predictions.keys()])

        stacked_score = np.average(base_scores, weights=base_weights)

        signal = (
            'bullish_research_signal'
            if stacked_score > 0.1
            else 'bearish_research_signal'
            if stacked_score < -0.1
            else 'neutral'
        )

        return {
            'signal': signal,
            'ensemble_score': stacked_score,
            'probability': (1.0 + stacked_score) / 2.0,
            'method': 'stacking',
        }

    def _voting(
        self,
        predictions: Dict[str, ModelPrediction],
        regime: Optional[str],
    ) -> dict:
        """Hard voting ensemble.

        Args:
            predictions: Model predictions
            regime: Market regime

        Returns:
            Aggregated prediction
        """
        signals = [pred.signal for pred in predictions.values()]

        bullish_votes = sum(1 for s in signals if 'bullish' in s)
        bearish_votes = sum(1 for s in signals if 'bearish' in s)
        neutral_votes = len(signals) - bullish_votes - bearish_votes

        # Majority vote
        if bullish_votes > bearish_votes and bullish_votes > neutral_votes:
            signal = 'bullish_research_signal'
            prob = bullish_votes / len(signals)
        elif bearish_votes > bullish_votes and bearish_votes > neutral_votes:
            signal = 'bearish_research_signal'
            prob = bearish_votes / len(signals)
        else:
            signal = 'neutral'
            prob = 0.33

        return {
            'signal': signal,
            'probability': prob,
            'votes': {
                'bullish': bullish_votes,
                'bearish': bearish_votes,
                'neutral': neutral_votes,
            },
            'method': 'voting',
        }

    def get_model_performance_summary(self) -> dict:
        """Get performance summary for all models.

        Returns:
            Summary of model accuracies and weights
        """
        summary = {}
        for name, history in self.performance_history.items():
            if history:
                summary[name] = {
                    'mean_accuracy': float(np.mean(history)),
                    'recent_accuracy': float(np.mean(history[-10:])),
                    'weight': float(self.weights.get(name, 0.0)),
                    'predictions_count': len(history),
                }
            else:
                summary[name] = {
                    'mean_accuracy': 0.0,
                    'recent_accuracy': 0.0,
                    'weight': float(self.weights.get(name, 0.0)),
                    'predictions_count': 0,
                }

        return summary



def _probability_stack(predictions):
    scores = np.asarray(predictions, dtype=float)
    if (scores.ndim != 3 or not scores.size or not np.isfinite(scores).all()
            or (scores < 0).any() or not np.allclose(scores.sum(axis=2), 1)):
        raise ValueError("Expected model x sample x class probabilities")
    return scores


def ensemble_weighted_average(predictions, weights):
    scores = _probability_stack(predictions)
    weights = np.asarray(weights, dtype=float)
    if (weights.shape != (len(scores),) or not np.isfinite(weights).all()
            or (weights < 0).any() or weights.sum() <= 0):
        raise ValueError("Expected nonnegative model weights with positive total")
    return np.average(scores, axis=0, weights=weights)


def calculate_model_agreement(predictions):
    """Mean fraction of models voting for the most popular class."""
    votes = _probability_stack(predictions).argmax(axis=2)
    return float(np.mean([np.bincount(row).max() / len(votes) for row in votes.T]))
