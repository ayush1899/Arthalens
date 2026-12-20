"""Performance Monitoring & Tracking - Real-time metrics collection.

Tracks:
- Forecast accuracy per time window
- Sharpe ratio & risk metrics
- Drift scores
- Model agreement
- Confidence calibration
- Prediction latency
- Error rates

Aggregation:
- Per hour
- Per day
- Per week
- Per model version
- Per instrument

Alerts:
- Accuracy below threshold
- Sharpe ratio degradation
- High drift detection
- Latency spikes

Dashboard Data:
- Current champion metrics
- Challenger performance
- Accuracy trends
- Drift history
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class MetricWindow:
    """Metrics for a time window."""
    
    window_start: datetime
    window_end: datetime
    
    # Counts
    prediction_count: int = 0
    evaluation_count: int = 0  # Predictions with outcomes
    
    # Accuracy
    correct_count: int = 0
    accuracy: float = 0.0
    
    # Direction accuracy (excluding neutral)
    directional_correct: int = 0
    directional_total: int = 0
    directional_accuracy: float = 0.0
    
    # Returns & risk
    total_return: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    
    # Confidence calibration
    brier_score: float = 0.0
    log_loss: float = 0.0
    expected_calibration_error: float = 0.0
    
    # Drift metrics
    drift_score: float = 0.0
    data_drift: float = 0.0
    concept_drift: float = 0.0
    
    # Model agreement (for ensembles)
    avg_model_agreement: float = 0.0
    
    # Latency
    avg_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0
    p99_latency_ms: float = 0.0
    
    # Errors
    error_count: int = 0
    timeout_count: int = 0
    
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    def duration_hours(self) -> float:
        """Duration of window in hours."""
        return (self.window_end - self.window_start).total_seconds() / 3600
    
    def accuracy_pct(self) -> float:
        """Accuracy as percentage."""
        return self.accuracy * 100
    
    def has_enough_data(self, min_samples: int = 30) -> bool:
        """Check if window has enough data for metrics."""
        return self.evaluation_count >= min_samples


@dataclass
class ModelPerformanceSnapshot:
    """Current performance snapshot for a model."""
    
    model_version_id: int
    model_key: str
    
    # Last 24 hours
    accuracy_24h: float
    accuracy_7d: float
    accuracy_30d: float
    
    # Latest window
    latest_window: Optional[MetricWindow] = None
    
    # Trend (improving, stable, degrading)
    accuracy_trend: str = "stable"  # improving, stable, degrading
    accuracy_trend_pct: float = 0.0  # % change
    
    # Drift status
    is_drifting: bool = False
    drift_severity: str = "low"  # low, medium, high, critical
    
    # Alert status
    has_alerts: bool = False
    alert_messages: List[str] = field(default_factory=list)
    
    # Last evaluation
    last_evaluated_at: datetime = None
    
    def is_degrading(self, threshold_pct: float = 5.0) -> bool:
        """Check if performance degrading."""
        return (
            self.accuracy_trend == "degrading" and
            abs(self.accuracy_trend_pct) >= threshold_pct
        )


class PerformanceTracker:
    """Tracks real-time performance metrics.
    
    Responsibilities:
    - Aggregate predictions & outcomes into windows
    - Calculate metrics for each window
    - Track trends
    - Detect anomalies
    - Generate alerts
    - Provide dashboard data
    
    Example:
        >>> tracker = PerformanceTracker(db_session)
        >>> tracker.record_outcome(prediction_id, actual, price)
        >>> metrics = tracker.get_window_metrics(model_version_id)
        >>> snapshot = tracker.get_performance_snapshot(model_version_id)
    """
    
    def __init__(self, db_session: Any = None):
        """Initialize tracker.
        
        Args:
            db_session: Database session
        """
        self.db = db_session
        self.logger = logger
        self._window_cache: Dict[str, MetricWindow] = {}
    
    def record_outcome(
        self,
        prediction_id: str,
        model_version_id: int,
        served_probs: np.ndarray,
        actual_outcome: int,
        actual_price: float,
        market_price_at_pred: float,
        prediction_time: datetime,
        evaluation_time: datetime,
        latency_ms: float,
    ) -> None:
        """Record prediction outcome for metrics.
        
        Args:
            prediction_id: Prediction ID
            model_version_id: Model version
            served_probs: Probabilities served (down, neutral, up)
            actual_outcome: Actual outcome (0, 1, 2)
            actual_price: Price at outcome time
            market_price_at_pred: Market price at prediction time
            prediction_time: When prediction made
            evaluation_time: When outcome evaluated
            latency_ms: Prediction latency
        """
        # In DB: INSERT into performance_records
        # This stores individual predictions for aggregation
        
        # Update window cache
        window_key = self._get_window_key(prediction_time, 'hourly')
        
        if window_key not in self._window_cache:
            self._window_cache[window_key] = MetricWindow(
                window_start=self._get_window_start(prediction_time, 'hourly'),
                window_end=self._get_window_end(prediction_time, 'hourly'),
            )
        
        window = self._window_cache[window_key]
        window.prediction_count += 1
        window.evaluation_count += 1
        window.avg_latency_ms = (
            (window.avg_latency_ms * (window.evaluation_count - 1) + latency_ms) /
            window.evaluation_count
        )
        
        # Update accuracy
        predicted = np.argmax(served_probs)
        is_correct = predicted == actual_outcome
        
        if is_correct:
            window.correct_count += 1
        
        window.accuracy = window.correct_count / window.evaluation_count
        
        # Update directional accuracy (exclude neutral)
        if actual_outcome != 1 and predicted != 1:  # Not neutral
            window.directional_total += 1
            if predicted == actual_outcome:
                window.directional_correct += 1
            window.directional_accuracy = (
                window.directional_correct / window.directional_total
            ) if window.directional_total > 0 else 0
        
        # Update return metrics
        actual_return = (actual_price - market_price_at_pred) / market_price_at_pred
        window.total_return += actual_return
        
        # Update calibration metrics
        self._update_calibration_metrics(window, served_probs, actual_outcome)
    
    def get_window_metrics(
        self,
        model_version_id: int,
        window_type: str = 'hourly',
        lookback_hours: int = 24,
    ) -> List[MetricWindow]:
        """Get metrics for recent time windows.
        
        Args:
            model_version_id: Model version ID
            window_type: 'hourly', 'daily', 'weekly'
            lookback_hours: How far back to look
            
        Returns:
            List of MetricWindow
        """
        # In DB: SELECT from aggregated_metrics
        # WHERE model_version_id = model_version_id
        # AND window_type = window_type
        # AND window_start > now() - interval
        # ORDER BY window_start DESC
        
        return list(self._window_cache.values())
    
    def get_accuracy_trend(
        self,
        model_version_id: int,
        days: int = 7,
    ) -> Dict[str, Any]:
        """Get accuracy trend over time.
        
        Args:
            model_version_id: Model version ID
            days: Lookback days
            
        Returns:
            Dict with:
            - dates: List of dates
            - accuracies: List of accuracies
            - trend: 'improving', 'stable', 'degrading'
            - trend_pct: Percentage change
        """
        # In DB: SELECT daily metrics for last N days
        # Calculate trend using linear regression
        
        windows = self.get_window_metrics(
            model_version_id,
            window_type='daily',
            lookback_hours=days * 24,
        )
        
        if not windows:
            return {
                'dates': [],
                'accuracies': [],
                'trend': 'unknown',
                'trend_pct': 0,
            }
        
        # Sort by time
        windows = sorted(windows, key=lambda w: w.window_start)
        
        dates = [w.window_start for w in windows]
        accuracies = [w.accuracy for w in windows]
        
        # Simple trend: compare first week vs second week
        midpoint = len(windows) // 2
        if midpoint > 0:
            first_half_avg = np.mean([w.accuracy for w in windows[:midpoint]])
            second_half_avg = np.mean([w.accuracy for w in windows[midpoint:]])
            
            trend_pct = (second_half_avg - first_half_avg) / first_half_avg * 100
            
            if trend_pct > 2:
                trend = 'improving'
            elif trend_pct < -2:
                trend = 'degrading'
            else:
                trend = 'stable'
        else:
            trend = 'unknown'
            trend_pct = 0
        
        return {
            'dates': dates,
            'accuracies': accuracies,
            'trend': trend,
            'trend_pct': trend_pct,
        }
    
    def get_performance_snapshot(
        self,
        model_version_id: int,
    ) -> ModelPerformanceSnapshot:
        """Get current performance snapshot for dashboard.
        
        Args:
            model_version_id: Model version ID
            
        Returns:
            ModelPerformanceSnapshot with current metrics & alerts
        """
        # Get metrics for different time windows
        windows_24h = self.get_window_metrics(
            model_version_id,
            window_type='hourly',
            lookback_hours=24,
        )
        windows_7d = self.get_window_metrics(
            model_version_id,
            window_type='hourly',
            lookback_hours=7*24,
        )
        windows_30d = self.get_window_metrics(
            model_version_id,
            window_type='daily',
            lookback_hours=30*24,
        )
        
        # Calculate average accuracy
        accuracy_24h = np.mean([w.accuracy for w in windows_24h]) if windows_24h else 0
        accuracy_7d = np.mean([w.accuracy for w in windows_7d]) if windows_7d else 0
        accuracy_30d = np.mean([w.accuracy for w in windows_30d]) if windows_30d else 0
        
        # Trend
        trend_data = self.get_accuracy_trend(model_version_id, days=7)
        
        # Check for alerts
        alerts = self._check_for_alerts(
            model_version_id,
            accuracy_24h,
            trend_data['trend'],
        )
        
        snapshot = ModelPerformanceSnapshot(
            model_version_id=model_version_id,
            model_key=f"model_{model_version_id}",
            accuracy_24h=accuracy_24h,
            accuracy_7d=accuracy_7d,
            accuracy_30d=accuracy_30d,
            latest_window=windows_24h[-1] if windows_24h else None,
            accuracy_trend=trend_data['trend'],
            accuracy_trend_pct=trend_data['trend_pct'],
            has_alerts=len(alerts) > 0,
            alert_messages=alerts,
            last_evaluated_at=datetime.utcnow(),
        )
        
        return snapshot
    
    def _get_window_key(self, timestamp: datetime, window_type: str) -> str:
        """Get cache key for window.
        
        Args:
            timestamp: Timestamp
            window_type: 'hourly', 'daily', 'weekly'
            
        Returns:
            Window key string
        """
        if window_type == 'hourly':
            return timestamp.strftime('%Y-%m-%d %H:00')
        elif window_type == 'daily':
            return timestamp.strftime('%Y-%m-%d')
        elif window_type == 'weekly':
            week_start = timestamp - timedelta(days=timestamp.weekday())
            return week_start.strftime('%Y-W%W')
        else:
            return timestamp.isoformat()
    
    def _get_window_start(self, timestamp: datetime, window_type: str) -> datetime:
        """Get window start time.
        
        Args:
            timestamp: Timestamp
            window_type: 'hourly', 'daily', 'weekly'
            
        Returns:
            Window start
        """
        if window_type == 'hourly':
            return timestamp.replace(minute=0, second=0, microsecond=0)
        elif window_type == 'daily':
            return timestamp.replace(hour=0, minute=0, second=0, microsecond=0)
        elif window_type == 'weekly':
            days_since_monday = timestamp.weekday()
            return (timestamp - timedelta(days=days_since_monday)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        else:
            return timestamp
    
    def _get_window_end(self, timestamp: datetime, window_type: str) -> datetime:
        """Get window end time.
        
        Args:
            timestamp: Timestamp
            window_type: 'hourly', 'daily', 'weekly'
            
        Returns:
            Window end
        """
        window_start = self._get_window_start(timestamp, window_type)
        
        if window_type == 'hourly':
            return window_start + timedelta(hours=1)
        elif window_type == 'daily':
            return window_start + timedelta(days=1)
        elif window_type == 'weekly':
            return window_start + timedelta(weeks=1)
        else:
            return window_start + timedelta(hours=1)
    
    def _update_calibration_metrics(
        self,
        window: MetricWindow,
        probs: np.ndarray,
        actual: int,
    ) -> None:
        """Update calibration metrics.
        
        Args:
            window: MetricWindow to update
            probs: Probabilities (3-element)
            actual: Actual outcome
        """
        # Update Brier score (mean squared error)
        expected = np.zeros(3)
        expected[actual] = 1
        
        brier_component = np.mean((probs - expected) ** 2)
        window.brier_score = (
            (window.brier_score * (window.evaluation_count - 1) + brier_component) /
            window.evaluation_count
        )
        
        # Update log loss
        log_loss_component = -np.log(np.clip(probs[actual], 1e-10, 1.0))
        window.log_loss = (
            (window.log_loss * (window.evaluation_count - 1) + log_loss_component) /
            window.evaluation_count
        )
    
    def _check_for_alerts(
        self,
        model_version_id: int,
        accuracy_24h: float,
        trend: str,
    ) -> List[str]:
        """Check for alert conditions.
        
        Args:
            model_version_id: Model version ID
            accuracy_24h: 24-hour accuracy
            trend: Trend from last 7 days
            
        Returns:
            List of alert messages
        """
        alerts = []
        
        # Alert: Accuracy below 55%
        if accuracy_24h < 0.55 and accuracy_24h > 0:
            alerts.append(f"⚠️ Low accuracy: {accuracy_24h*100:.0f}%")
        
        # Alert: Significant degradation
        if trend == 'degrading':
            alerts.append("⚠️ Performance degrading (last 7 days)")
        
        return alerts
