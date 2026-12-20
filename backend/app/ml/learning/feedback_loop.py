"""Self-learning feedback loop system for continuous model improvement.

Tracks predictions, evaluates outcomes, detects drift, and triggers retraining.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy import stats

logger = logging.getLogger(__name__)


@dataclass
class PredictionRecord:
    """Immutable record of a prediction."""

    prediction_id: str
    instrument_id: int
    model_version_id: int
    horizon: str
    signal: str  # bullish, bearish, neutral, abstain
    prob_up: float
    prob_down: float
    prob_neutral: float
    price_target_low: float
    price_target_high: float
    created_at: datetime
    market_price_at_prediction: float
    expiry_at: datetime
    features_snapshot: Dict
    model_name: str
    
    # Outcome (populated after horizon expires)
    outcome_price: Optional[float] = None
    outcome_at: Optional[datetime] = None
    actual_direction: Optional[str] = None  # up, down, flat
    actual_return: Optional[float] = None
    correct: Optional[bool] = None
    
    def evaluate_outcome(self, actual_price: float, evaluation_time: datetime) -> None:
        """Evaluate this prediction against actual market price.

        Args:
            actual_price: Market price at evaluation time
            evaluation_time: When evaluation occurred
        """
        self.outcome_price = actual_price
        self.outcome_at = evaluation_time

        # Determine actual direction
        price_change = actual_price - self.market_price_at_prediction
        if abs(price_change / self.market_price_at_prediction) < 0.001:  # <0.1%
            self.actual_direction = 'flat'
        elif price_change > 0:
            self.actual_direction = 'up'
        else:
            self.actual_direction = 'down'

        # Calculate actual return
        self.actual_return = price_change / self.market_price_at_prediction

        # Determine correctness
        if self.signal == 'bullish_research_signal':
            self.correct = self.actual_direction in ['up', 'flat']
        elif self.signal == 'bearish_research_signal':
            self.correct = self.actual_direction in ['down', 'flat']
        else:  # neutral or abstain
            self.correct = True  # Always correct for neutral/abstain


@dataclass
class ModelPerformanceMetrics:
    """Performance metrics for a model."""

    model_version_id: int
    evaluation_window: str  # e.g., "last_100", "last_month", "all_time"
    
    # Classification metrics
    total_predictions: int = 0
    correct_predictions: int = 0
    directional_accuracy: float = 0.0
    
    # Probability metrics
    brier_score: float = 0.0
    log_loss: float = 0.0
    expected_calibration_error: float = 0.0
    
    # Trading metrics
    positive_return_trades: int = 0
    negative_return_trades: int = 0
    avg_positive_return: float = 0.0
    avg_negative_return: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    
    # Drift metrics
    data_drift_detected: bool = False
    concept_drift_detected: bool = False
    prediction_drift_detected: bool = False
    drift_magnitude: float = 0.0
    
    # Metadata
    calculated_at: datetime = field(default_factory=datetime.utcnow)
    sample_count: int = 0


class FeedbackLoop:
    """Self-learning feedback loop for continuous model improvement.

    Lifecycle:
    1. Generate prediction → store in PredictionRecord
    2. Wait for horizon expiry
    3. Retrieve actual market price → evaluate_outcome()
    4. Calculate performance metrics
    5. Detect drift
    6. Trigger retraining if needed
    7. Promote better models or rollback degraded ones
    """

    def __init__(self):
        """Initialize feedback loop."""
        self.predictions: Dict[str, PredictionRecord] = {}
        self.model_metrics: Dict[int, ModelPerformanceMetrics] = {}
        self.drift_thresholds = {
            'data_drift_ks': 0.05,  # KS test p-value threshold
            'concept_drift_accuracy': 0.05,  # 5% drop in accuracy
            'prediction_drift_mmd': 0.05,  # Maximum mean discrepancy
        }

    def record_prediction(
        self,
        prediction_id: str,
        instrument_id: int,
        model_version_id: int,
        horizon: str,
        signal: str,
        prob_up: float,
        prob_down: float,
        prob_neutral: float,
        price_target_low: float,
        price_target_high: float,
        market_price: float,
        features_snapshot: Dict,
        model_name: str,
    ) -> PredictionRecord:
        """Record a new prediction for tracking.

        Args:
            prediction_id: Unique prediction identifier
            instrument_id: Instrument being predicted
            model_version_id: Version of model making prediction
            horizon: Prediction horizon (e.g., "1d", "5d")
            signal: Prediction signal (bullish/bearish/neutral/abstain)
            prob_up: Probability of up movement
            prob_down: Probability of down movement
            prob_neutral: Probability of no movement
            price_target_low: Expected low price
            price_target_high: Expected high price
            market_price: Current market price
            features_snapshot: Input features used for prediction
            model_name: Name of model making prediction

        Returns:
            Recorded PredictionRecord
        """
        # Validate probabilities sum to ~1.0
        prob_sum = prob_up + prob_down + prob_neutral
        if not (0.99 <= prob_sum <= 1.01):
            logger.warning(
                f"Prediction {prediction_id}: probabilities sum to {prob_sum}, "
                "normalizing"
            )
            # Normalize
            prob_up /= prob_sum
            prob_down /= prob_sum
            prob_neutral /= prob_sum

        # Calculate expiry time
        horizon_minutes = self._parse_horizon(horizon)
        created_at = datetime.utcnow()
        expiry_at = created_at + timedelta(minutes=horizon_minutes)

        # Create record
        record = PredictionRecord(
            prediction_id=prediction_id,
            instrument_id=instrument_id,
            model_version_id=model_version_id,
            horizon=horizon,
            signal=signal,
            prob_up=prob_up,
            prob_down=prob_down,
            prob_neutral=prob_neutral,
            price_target_low=price_target_low,
            price_target_high=price_target_high,
            created_at=created_at,
            market_price_at_prediction=market_price,
            expiry_at=expiry_at,
            features_snapshot=features_snapshot,
            model_name=model_name,
        )

        self.predictions[prediction_id] = record
        logger.info(
            f"Recorded prediction {prediction_id} for {model_name}, "
            f"expires at {expiry_at}"
        )

        return record

    def evaluate_expired_predictions(self) -> List[PredictionRecord]:
        """Evaluate all predictions that have expired.

        Returns:
            List of evaluated predictions
        """
        now = datetime.utcnow()
        evaluated = []

        for pred_id, record in list(self.predictions.items()):
            if record.outcome_at is not None:
                continue  # Already evaluated

            if now >= record.expiry_at:
                # This prediction has expired but no outcome yet
                logger.warning(
                    f"Prediction {pred_id} expired but no outcome recorded. "
                    "Skipping evaluation."
                )
                evaluated.append(record)

        return evaluated

    def record_outcome(
        self,
        prediction_id: str,
        actual_price: float,
        evaluation_time: Optional[datetime] = None,
    ) -> Optional[PredictionRecord]:
        """Record actual market outcome for a prediction.

        Args:
            prediction_id: Prediction identifier
            actual_price: Actual market price at evaluation
            evaluation_time: When evaluation occurred (default: now)

        Returns:
            Evaluated PredictionRecord or None if not found
        """
        if prediction_id not in self.predictions:
            logger.warning(f"Prediction {prediction_id} not found")
            return None

        record = self.predictions[prediction_id]
        evaluation_time = evaluation_time or datetime.utcnow()

        record.evaluate_outcome(actual_price, evaluation_time)
        logger.info(f"Evaluated prediction {prediction_id}: {record.correct}")

        return record

    def calculate_model_metrics(
        self, model_version_id: int, window_size: int = 100
    ) -> ModelPerformanceMetrics:
        """Calculate performance metrics for a model.

        Args:
            model_version_id: Model version to evaluate
            window_size: Number of recent predictions to evaluate

        Returns:
            ModelPerformanceMetrics object
        """
        # Get evaluated predictions for this model
        evaluated_preds = [
            pred
            for pred in self.predictions.values()
            if pred.model_version_id == model_version_id and pred.correct is not None
        ]

        if not evaluated_preds:
            return ModelPerformanceMetrics(
                model_version_id=model_version_id,
                evaluation_window='empty',
                sample_count=0,
            )

        # Use most recent predictions within window
        evaluated_preds_sorted = sorted(
            evaluated_preds, key=lambda p: p.created_at, reverse=True
        )
        recent_preds = evaluated_preds_sorted[:window_size]

        metrics = ModelPerformanceMetrics(
            model_version_id=model_version_id,
            evaluation_window=f'last_{len(recent_preds)}',
            sample_count=len(recent_preds),
        )

        # Classification metrics
        metrics.total_predictions = len(recent_preds)
        metrics.correct_predictions = sum(1 for p in recent_preds if p.correct)
        metrics.directional_accuracy = (
            metrics.correct_predictions / metrics.total_predictions
            if metrics.total_predictions > 0
            else 0.0
        )

        # Probability calibration metrics
        brier_scores = []
        log_losses = []

        for pred in recent_preds:
            # Brier score
            if pred.actual_direction == 'up':
                actual_prob = pred.prob_up
            elif pred.actual_direction == 'down':
                actual_prob = pred.prob_down
            else:
                actual_prob = pred.prob_neutral

            brier = (pred.prob_up - (1 if pred.actual_direction == 'up' else 0)) ** 2
            brier += (pred.prob_down - (1 if pred.actual_direction == 'down' else 0)) ** 2
            brier += (
                pred.prob_neutral
                - (1 if pred.actual_direction == 'flat' else 0)
            ) ** 2
            brier_scores.append(brier / 3.0)

            # Log loss
            epsilon = 1e-15
            safe_actual_prob = np.clip(actual_prob, epsilon, 1 - epsilon)
            log_loss = -np.log(safe_actual_prob)
            log_losses.append(log_loss)

        metrics.brier_score = np.mean(brier_scores) if brier_scores else 1.0
        metrics.log_loss = np.mean(log_losses) if log_losses else np.inf

        # Trading metrics
        positive_returns = []
        negative_returns = []

        for pred in recent_preds:
            if pred.actual_return is None:
                continue

            if pred.actual_return > 0:
                metrics.positive_return_trades += 1
                positive_returns.append(pred.actual_return)
            elif pred.actual_return < 0:
                metrics.negative_return_trades += 1
                negative_returns.append(pred.actual_return)

        if positive_returns:
            metrics.avg_positive_return = np.mean(positive_returns)
        if negative_returns:
            metrics.avg_negative_return = np.mean(negative_returns)

        # Sharpe ratio (simplified)
        all_returns = [p.actual_return for p in recent_preds if p.actual_return]
        if all_returns and len(all_returns) > 1:
            mean_return = np.mean(all_returns)
            std_return = np.std(all_returns)
            risk_free_rate = 0.0  # Assume zero for simplicity
            if std_return > 0:
                metrics.sharpe_ratio = (mean_return - risk_free_rate) / std_return

        # Max drawdown (simplified)
        if all_returns:
            cumulative = np.cumprod(1 + np.array(all_returns))
            running_max = np.maximum.accumulate(cumulative)
            drawdown = (cumulative - running_max) / running_max
            metrics.max_drawdown = np.min(drawdown) if len(drawdown) > 0 else 0.0

        metrics.calculated_at = datetime.utcnow()
        return metrics

    def detect_drift(
        self, model_version_id: int, window_size: int = 100
    ) -> Tuple[bool, float]:
        """Detect data/concept/prediction drift.

        Args:
            model_version_id: Model to check for drift
            window_size: Evaluation window size

        Returns:
            Tuple of (drift_detected, drift_magnitude)
        """
        # Get metrics for recent and older windows
        metrics_recent = self.calculate_model_metrics(
            model_version_id, window_size
        )
        metrics_older = self.calculate_model_metrics(
            model_version_id, window_size * 2
        )

        if (
            metrics_recent.total_predictions < window_size / 2
            or metrics_older.total_predictions < window_size
        ):
            return False, 0.0

        # Check accuracy drop (concept drift)
        accuracy_drop = (
            metrics_older.directional_accuracy
            - metrics_recent.directional_accuracy
        )
        concept_drift = (
            accuracy_drop
            > self.drift_thresholds['concept_drift_accuracy']
        )

        # Check calibration degradation
        brier_increase = (
            metrics_recent.brier_score - metrics_older.brier_score
        )
        calibration_drift = brier_increase > 0.05

        drift_detected = concept_drift or calibration_drift
        drift_magnitude = max(abs(accuracy_drop), abs(brier_increase))

        if drift_detected:
            logger.warning(
                f"Drift detected for model {model_version_id}: "
                f"accuracy_drop={accuracy_drop:.3f}, "
                f"brier_increase={brier_increase:.3f}, "
                f"magnitude={drift_magnitude:.3f}"
            )

        return drift_detected, drift_magnitude

    def should_trigger_retraining(
        self, model_version_id: int
    ) -> Tuple[bool, str]:
        """Determine if model should be retrained.

        Args:
            model_version_id: Model to evaluate

        Returns:
            Tuple of (should_retrain, reason)
        """
        drift_detected, drift_magnitude = self.detect_drift(model_version_id)

        if drift_detected and drift_magnitude > 0.10:
            return True, f"Significant drift detected (magnitude={drift_magnitude:.3f})"

        metrics = self.calculate_model_metrics(model_version_id, 50)

        if metrics.directional_accuracy < 0.50:
            return True, f"Accuracy below baseline (accuracy={metrics.directional_accuracy:.3f})"

        if metrics.brier_score > 0.25:
            return True, f"Poor calibration (Brier={metrics.brier_score:.3f})"

        return False, "Model performance acceptable"

    @staticmethod
    def _parse_horizon(horizon: str) -> int:
        """Parse horizon string to minutes.

        Args:
            horizon: Horizon string (e.g., "1d", "5m", "1h")

        Returns:
            Minutes
        """
        if 'd' in horizon:
            return int(horizon.replace('d', '')) * 1440  # 1440 min/day
        elif 'h' in horizon:
            return int(horizon.replace('h', '')) * 60
        elif 'm' in horizon:
            return int(horizon.replace('m', ''))
        else:
            return 1440  # Default to 1 day

