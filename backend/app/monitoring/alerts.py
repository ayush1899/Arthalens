"""
Alert System - Generate and dispatch alerts for critical events.

Alert Types:
- DRAWDOWN_ALERT: Portfolio exceeds drawdown limit
- RISK_LIMIT_EXCEEDED: VaR exceeds configured limit
- SIGNAL_ANOMALY: Signal confidence unusually low
- DRIFT_DETECTED: Model performance degradation
- MODEL_FAILURE: Model error rate too high
- API_ERROR_SPIKE: Too many API errors
- HIGH_LATENCY: API response time too high
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Callable, Optional
from enum import Enum

logger = logging.getLogger(__name__)


class AlertSeverity(str, Enum):
    """Alert severity levels."""
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AlertType(str, Enum):
    """Alert types."""
    DRAWDOWN_ALERT = "DRAWDOWN_ALERT"
    RISK_LIMIT_EXCEEDED = "RISK_LIMIT_EXCEEDED"
    SIGNAL_ANOMALY = "SIGNAL_ANOMALY"
    DRIFT_DETECTED = "DRIFT_DETECTED"
    MODEL_FAILURE = "MODEL_FAILURE"
    API_ERROR_SPIKE = "API_ERROR_SPIKE"
    HIGH_LATENCY = "HIGH_LATENCY"


@dataclass
class Alert:
    """Alert data model."""
    alert_id: str
    alert_type: AlertType
    severity: AlertSeverity
    message: str
    portfolio_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    def dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "alert_id": self.alert_id,
            "alert_type": self.alert_type.value,
            "severity": self.severity.value,
            "message": self.message,
            "portfolio_id": self.portfolio_id,
            "created_at": self.created_at.isoformat(),
        }


class AlertHandler:
    """Base class for alert handlers."""
    
    async def send(self, alert: Alert) -> bool:
        """Send alert. Must be implemented by subclasses."""
        raise NotImplementedError


class SlackAlertHandler(AlertHandler):
    """Send alerts to Slack."""
    
    def __init__(self, webhook_url: Optional[str] = None):
        """Initialize Slack handler."""
        self.webhook_url = webhook_url
        self.enabled = webhook_url is not None
    
    async def send(self, alert: Alert) -> bool:
        """Send alert to Slack."""
        if not self.enabled:
            logger.debug("Slack alerts disabled")
            return False
        
        try:
            # In production: use aiohttp to send to webhook
            logger.info(f"Slack alert sent: {alert.message}")
            return True
        except Exception as e:
            logger.error(f"Failed to send Slack alert: {e}")
            return False


class EmailAlertHandler(AlertHandler):
    """Send alerts via email."""
    
    def __init__(self, smtp_config: Optional[Dict] = None):
        """Initialize email handler."""
        self.smtp_config = smtp_config
        self.enabled = smtp_config is not None
    
    async def send(self, alert: Alert) -> bool:
        """Send alert via email."""
        if not self.enabled:
            logger.debug("Email alerts disabled")
            return False
        
        try:
            # In production: use aiosmtplib to send email
            logger.info(f"Email alert sent: {alert.message}")
            return True
        except Exception as e:
            logger.error(f"Failed to send email alert: {e}")
            return False


class LogAlertHandler(AlertHandler):
    """Log alerts to file."""
    
    async def send(self, alert: Alert) -> bool:
        """Log alert."""
        try:
            logger.warning(f"[{alert.severity.value}] {alert.alert_type.value}: {alert.message}")
            return True
        except Exception as e:
            logger.error(f"Failed to log alert: {e}")
            return False


class AlertTrigger:
    """Define and check alert trigger conditions."""
    
    @staticmethod
    def check_drawdown_alert(current_drawdown: float, threshold: float) -> bool:
        """Check if drawdown exceeds threshold."""
        return current_drawdown < threshold
    
    @staticmethod
    def check_risk_limit(var_95: float, risk_limit: float) -> bool:
        """Check if VaR exceeds limit."""
        return var_95 > risk_limit
    
    @staticmethod
    def check_signal_anomaly(confidence: float, min_confidence: float = 0.5) -> bool:
        """Check if signal confidence is anomalously low."""
        return confidence < min_confidence
    
    @staticmethod
    def check_drift_detected(performance_degradation: float, threshold: float = 0.05) -> bool:
        """Check if model drift detected."""
        return performance_degradation > threshold
    
    @staticmethod
    def check_model_failure(error_rate: float, threshold: float = 0.1) -> bool:
        """Check if model error rate too high."""
        return error_rate > threshold
    
    @staticmethod
    def check_api_error_spike(error_rate: float, threshold: float = 0.05) -> bool:
        """Check if API error rate spiked."""
        return error_rate > threshold
    
    @staticmethod
    def check_high_latency(latency_ms: float, threshold: float = 1000) -> bool:
        """Check if API latency too high."""
        return latency_ms > threshold


class AlertService:
    """Centralized alert management service."""
    
    def __init__(self):
        """Initialize alert service."""
        self.handlers: List[AlertHandler] = []
        self.alert_history: List[Alert] = []
        self.max_history = 1000
        self._alert_counter = 0
    
    def add_handler(self, handler: AlertHandler) -> None:
        """Register an alert handler."""
        self.handlers.append(handler)
        logger.info(f"Added alert handler: {type(handler).__name__}")
    
    async def create_alert(
        self,
        alert_type: AlertType,
        severity: AlertSeverity,
        message: str,
        portfolio_id: Optional[str] = None,
    ) -> Alert:
        """Create and dispatch alert."""
        self._alert_counter += 1
        alert = Alert(
            alert_id=f"alert_{self._alert_counter}",
            alert_type=alert_type,
            severity=severity,
            message=message,
            portfolio_id=portfolio_id,
        )
        
        # Store in history
        self.alert_history.append(alert)
        if len(self.alert_history) > self.max_history:
            self.alert_history.pop(0)
        
        # Dispatch to handlers
        dispatch_tasks = [handler.send(alert) for handler in self.handlers]
        results = []
        for task in dispatch_tasks:
            try:
                # In production: use asyncio.gather
                results.append(await task if hasattr(task, '__await__') else task)
            except Exception as e:
                logger.error(f"Error dispatching alert: {e}")
                results.append(False)
        
        logger.info(f"Alert created: {alert.alert_id} ({alert.severity.value})")
        return alert
    
    async def check_and_alert(
        self,
        condition_name: str,
        condition_met: bool,
        message: str,
        severity: AlertSeverity = AlertSeverity.WARNING,
        portfolio_id: Optional[str] = None,
    ) -> Optional[Alert]:
        """Check condition and create alert if met."""
        if not condition_met:
            return None
        
        # Map condition name to alert type
        alert_type_map = {
            "drawdown": AlertType.DRAWDOWN_ALERT,
            "risk_limit": AlertType.RISK_LIMIT_EXCEEDED,
            "signal_anomaly": AlertType.SIGNAL_ANOMALY,
            "drift": AlertType.DRIFT_DETECTED,
            "model_failure": AlertType.MODEL_FAILURE,
            "api_error": AlertType.API_ERROR_SPIKE,
            "latency": AlertType.HIGH_LATENCY,
        }
        
        alert_type = alert_type_map.get(condition_name, AlertType.SIGNAL_ANOMALY)
        
        return await self.create_alert(
            alert_type=alert_type,
            severity=severity,
            message=message,
            portfolio_id=portfolio_id,
        )
    
    def get_alert_history(self, limit: int = 10) -> List[Dict]:
        """Get recent alert history."""
        return [alert.dict() for alert in self.alert_history[-limit:]]
    
    def get_alerts_by_type(self, alert_type: AlertType) -> List[Alert]:
        """Get alerts by type."""
        return [a for a in self.alert_history if a.alert_type == alert_type]
    
    def get_alerts_by_severity(self, severity: AlertSeverity) -> List[Alert]:
        """Get alerts by severity."""
        return [a for a in self.alert_history if a.severity == severity]
    
    def clear_history(self) -> None:
        """Clear alert history."""
        self.alert_history.clear()
        logger.info("Alert history cleared")


# Global alert service instance
_alert_service: Optional[AlertService] = None


def get_alert_service() -> AlertService:
    """Get or create global alert service."""
    global _alert_service
    if _alert_service is None:
        _alert_service = AlertService()
        # Add default handlers
        _alert_service.add_handler(LogAlertHandler())
    return _alert_service
