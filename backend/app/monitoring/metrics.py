"""
Metrics Collection - Track system performance and portfolio metrics.

Collects:
- API metrics (requests, latency, errors)
- Portfolio performance (returns, sharpe, drawdown)
- Risk metrics (VaR, volatility, correlation)
- Model health (accuracy, drift, training time)
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional
from collections import deque

logger = logging.getLogger(__name__)


@dataclass
class APIMetric:
    """API metric data point."""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    total_requests: int = 0
    total_errors: int = 0
    total_success: int = 0
    avg_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0
    p99_latency_ms: float = 0.0
    
    def dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "timestamp": self.timestamp.isoformat(),
            "total_requests": self.total_requests,
            "total_errors": self.total_errors,
            "total_success": self.total_success,
            "error_rate": self.total_errors / max(1, self.total_requests),
            "avg_latency_ms": self.avg_latency_ms,
            "p95_latency_ms": self.p95_latency_ms,
            "p99_latency_ms": self.p99_latency_ms,
        }


@dataclass
class PortfolioMetric:
    """Portfolio metric data point."""
    portfolio_id: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    total_value: float = 0.0
    daily_return: float = 0.0
    weekly_return: float = 0.0
    monthly_return: float = 0.0
    ytd_return: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    var_95: float = 0.0
    
    def dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "portfolio_id": self.portfolio_id,
            "timestamp": self.timestamp.isoformat(),
            "total_value": self.total_value,
            "daily_return": self.daily_return,
            "weekly_return": self.weekly_return,
            "monthly_return": self.monthly_return,
            "ytd_return": self.ytd_return,
            "sharpe_ratio": self.sharpe_ratio,
            "max_drawdown": self.max_drawdown,
            "var_95": self.var_95,
        }


@dataclass
class ModelMetric:
    """Model health metric data point."""
    model_name: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    accuracy: float = 0.0
    training_time_seconds: float = 0.0
    inference_time_ms: float = 0.0
    drift_score: float = 0.0
    drift_detected: bool = False
    last_training: Optional[datetime] = None
    
    def dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "model_name": self.model_name,
            "timestamp": self.timestamp.isoformat(),
            "accuracy": self.accuracy,
            "training_time_seconds": self.training_time_seconds,
            "inference_time_ms": self.inference_time_ms,
            "drift_score": self.drift_score,
            "drift_detected": self.drift_detected,
            "last_training": self.last_training.isoformat() if self.last_training else None,
        }


class MetricsCollector:
    """Collect and store system metrics."""
    
    def __init__(self, max_history: int = 1000):
        """Initialize metrics collector."""
        self.max_history = max_history
        self.api_metrics: deque = deque(maxlen=max_history)
        self.portfolio_metrics: Dict[str, deque] = {}
        self.model_metrics: Dict[str, deque] = {}
    
    def record_api_metric(
        self,
        requests: int,
        errors: int,
        latencies: List[float],
    ) -> APIMetric:
        """Record API metric."""
        metric = APIMetric(
            total_requests=requests,
            total_errors=errors,
            total_success=requests - errors,
            avg_latency_ms=sum(latencies) / len(latencies) if latencies else 0.0,
        )
        
        # Calculate percentiles
        if latencies:
            sorted_latencies = sorted(latencies)
            metric.p95_latency_ms = sorted_latencies[int(len(sorted_latencies) * 0.95)]
            metric.p99_latency_ms = sorted_latencies[int(len(sorted_latencies) * 0.99)]
        
        self.api_metrics.append(metric)
        logger.debug(f"Recorded API metric: {metric.dict()['error_rate']:.2%} error rate")
        return metric
    
    def record_portfolio_metric(
        self,
        portfolio_id: str,
        total_value: float,
        daily_return: float,
        sharpe_ratio: float,
        max_drawdown: float,
        var_95: float,
    ) -> PortfolioMetric:
        """Record portfolio metric."""
        if portfolio_id not in self.portfolio_metrics:
            self.portfolio_metrics[portfolio_id] = deque(maxlen=self.max_history)
        
        metric = PortfolioMetric(
            portfolio_id=portfolio_id,
            total_value=total_value,
            daily_return=daily_return,
            sharpe_ratio=sharpe_ratio,
            max_drawdown=max_drawdown,
            var_95=var_95,
        )
        
        self.portfolio_metrics[portfolio_id].append(metric)
        logger.debug(f"Recorded portfolio metric for {portfolio_id}")
        return metric
    
    def record_model_metric(
        self,
        model_name: str,
        accuracy: float,
        training_time: float,
        inference_time: float,
        drift_score: float,
    ) -> ModelMetric:
        """Record model health metric."""
        if model_name not in self.model_metrics:
            self.model_metrics[model_name] = deque(maxlen=self.max_history)
        
        drift_detected = drift_score > 0.05  # Threshold
        
        metric = ModelMetric(
            model_name=model_name,
            accuracy=accuracy,
            training_time_seconds=training_time,
            inference_time_ms=inference_time,
            drift_score=drift_score,
            drift_detected=drift_detected,
            last_training=datetime.utcnow(),
        )
        
        self.model_metrics[model_name].append(metric)
        logger.debug(f"Recorded model metric for {model_name}: accuracy={accuracy:.2%}")
        return metric
    
    def get_latest_api_metrics(self, limit: int = 10) -> List[Dict]:
        """Get latest API metrics."""
        metrics = list(self.api_metrics)[-limit:]
        return [m.dict() for m in metrics]
    
    def get_latest_portfolio_metrics(self, portfolio_id: str, limit: int = 10) -> List[Dict]:
        """Get latest portfolio metrics."""
        if portfolio_id not in self.portfolio_metrics:
            return []
        
        metrics = list(self.portfolio_metrics[portfolio_id])[-limit:]
        return [m.dict() for m in metrics]
    
    def get_latest_model_metrics(self, model_name: str, limit: int = 10) -> List[Dict]:
        """Get latest model metrics."""
        if model_name not in self.model_metrics:
            return []
        
        metrics = list(self.model_metrics[model_name])[-limit:]
        return [m.dict() for m in metrics]
    
    def get_current_api_health(self) -> Dict:
        """Get current API health status."""
        if not self.api_metrics:
            return {"status": "no_data"}
        
        latest = list(self.api_metrics)[-1]
        metric_dict = latest.dict()
        
        # Determine health status
        if metric_dict["error_rate"] > 0.1:
            status = "degraded"
        elif metric_dict["error_rate"] > 0.05:
            status = "warning"
        else:
            status = "healthy"
        
        return {
            "status": status,
            "metrics": metric_dict,
        }
    
    def get_portfolio_health(self, portfolio_id: str) -> Dict:
        """Get portfolio health status."""
        if portfolio_id not in self.portfolio_metrics:
            return {"status": "unknown"}
        
        metrics_list = list(self.portfolio_metrics[portfolio_id])
        if not metrics_list:
            return {"status": "no_data"}
        
        latest = metrics_list[-1]
        metric_dict = latest.dict()
        
        # Determine health status
        if latest.max_drawdown < -0.2:
            status = "critical"
        elif latest.max_drawdown < -0.1:
            status = "warning"
        else:
            status = "healthy"
        
        return {
            "status": status,
            "metrics": metric_dict,
        }
    
    def clear_history(self) -> None:
        """Clear all metrics history."""
        self.api_metrics.clear()
        self.portfolio_metrics.clear()
        self.model_metrics.clear()
        logger.info("Metrics history cleared")


class PerformanceTracker:
    """Track performance against benchmarks."""
    
    def __init__(self):
        """Initialize performance tracker."""
        self.performance_history: Dict[str, List[Dict]] = {}
    
    def record_performance(
        self,
        portfolio_id: str,
        daily_return: float,
        weekly_return: float,
        monthly_return: float,
        benchmark_return: float,
        outperformance: float,
    ) -> Dict:
        """Record portfolio performance."""
        if portfolio_id not in self.performance_history:
            self.performance_history[portfolio_id] = []
        
        performance_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "daily_return": daily_return,
            "weekly_return": weekly_return,
            "monthly_return": monthly_return,
            "benchmark_return": benchmark_return,
            "outperformance": outperformance,
        }
        
        self.performance_history[portfolio_id].append(performance_data)
        return performance_data
    
    def calculate_win_rate(self, portfolio_id: str, period_days: int = 30) -> float:
        """Calculate win rate (days portfolio outperformed)."""
        if portfolio_id not in self.performance_history:
            return 0.0
        
        performances = self.performance_history[portfolio_id]
        if not performances:
            return 0.0
        
        outperforming = sum(1 for p in performances if p["outperformance"] > 0)
        return outperforming / len(performances) if performances else 0.0
    
    def get_performance_metrics(self, portfolio_id: str) -> Dict:
        """Get comprehensive performance metrics."""
        if portfolio_id not in self.performance_history:
            return {}
        
        performances = self.performance_history[portfolio_id]
        if not performances:
            return {}
        
        daily_returns = [p["daily_return"] for p in performances]
        outperformances = [p["outperformance"] for p in performances]
        
        return {
            "win_rate": self.calculate_win_rate(portfolio_id),
            "avg_daily_return": sum(daily_returns) / len(daily_returns),
            "avg_outperformance": sum(outperformances) / len(outperformances),
            "best_day": max(daily_returns),
            "worst_day": min(daily_returns),
            "tracking_error": self._calculate_tracking_error(outperformances),
        }
    
    @staticmethod
    def _calculate_tracking_error(outperformances: List[float]) -> float:
        """Calculate tracking error (std dev of outperformance)."""
        if not outperformances:
            return 0.0
        
        mean = sum(outperformances) / len(outperformances)
        variance = sum((x - mean) ** 2 for x in outperformances) / len(outperformances)
        return variance ** 0.5


# Global metrics instance
_metrics_collector: Optional[MetricsCollector] = None
_performance_tracker: Optional[PerformanceTracker] = None


def get_metrics_collector() -> MetricsCollector:
    """Get or create metrics collector."""
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector


def get_performance_tracker() -> PerformanceTracker:
    """Get or create performance tracker."""
    global _performance_tracker
    if _performance_tracker is None:
        _performance_tracker = PerformanceTracker()
    return _performance_tracker
