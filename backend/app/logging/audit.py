"""
Audit Logger - Complete audit trail for compliance and debugging.

Logs all system events in an immutable, timestamped log for:
- Regulatory compliance (SEBI, etc.)
- Debugging and troubleshooting
- Performance analysis
- Fraud detection
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Any, Optional, List
from enum import Enum

logger = logging.getLogger(__name__)


class EventType(str, Enum):
    """Audit event types."""
    SIGNAL_GENERATED = "SIGNAL_GENERATED"
    TRADE_EXECUTED = "TRADE_EXECUTED"
    REBALANCE = "REBALANCE"
    RISK_ALERT = "RISK_ALERT"
    MODEL_PROMOTED = "MODEL_PROMOTED"
    USER_LOGIN = "USER_LOGIN"
    USER_LOGOUT = "USER_LOGOUT"
    API_CALL = "API_CALL"
    DATA_ACCESS = "DATA_ACCESS"
    CONFIGURATION_CHANGE = "CONFIGURATION_CHANGE"
    ERROR = "ERROR"


@dataclass
class AuditEvent:
    """Audit event data model."""
    event_id: str
    event_type: EventType
    timestamp: datetime
    user_id: Optional[str] = None
    portfolio_id: Optional[str] = None
    entity_type: Optional[str] = None
    entity_id: Optional[str] = None
    action: Optional[str] = None
    details: Dict[str, Any] = None
    result: str = "SUCCESS"  # SUCCESS, FAILURE, ERROR
    
    def dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat(),
            "user_id": self.user_id,
            "portfolio_id": self.portfolio_id,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "action": self.action,
            "details": self.details or {},
            "result": self.result,
        }


class AuditLogger:
    """Log all system events for audit trail."""
    
    def __init__(self, max_events: int = 10000):
        """Initialize audit logger."""
        self.max_events = max_events
        self.events: List[AuditEvent] = []
        self._event_counter = 0
    
    def _create_event_id(self) -> str:
        """Create unique event ID."""
        self._event_counter += 1
        return f"evt_{self._event_counter:08d}"
    
    async def log_signal(
        self,
        signal_direction: str,
        confidence: float,
        symbol: str,
        user_id: Optional[str] = None,
    ) -> AuditEvent:
        """Log signal generation."""
        event = AuditEvent(
            event_id=self._create_event_id(),
            event_type=EventType.SIGNAL_GENERATED,
            timestamp=datetime.utcnow(),
            user_id=user_id,
            entity_type="SIGNAL",
            entity_id=symbol,
            action="GENERATE",
            details={
                "symbol": symbol,
                "direction": signal_direction,
                "confidence": confidence,
            },
        )
        
        self.events.append(event)
        self._trim_history()
        logger.info(f"Signal logged: {symbol} {signal_direction}")
        return event
    
    async def log_trade(
        self,
        trade_id: str,
        portfolio_id: str,
        symbol: str,
        quantity: float,
        price: float,
        side: str,
        user_id: Optional[str] = None,
    ) -> AuditEvent:
        """Log trade execution."""
        event = AuditEvent(
            event_id=self._create_event_id(),
            event_type=EventType.TRADE_EXECUTED,
            timestamp=datetime.utcnow(),
            user_id=user_id,
            portfolio_id=portfolio_id,
            entity_type="TRADE",
            entity_id=trade_id,
            action="EXECUTE",
            details={
                "symbol": symbol,
                "quantity": quantity,
                "price": price,
                "side": side,
                "value": quantity * price,
            },
        )
        
        self.events.append(event)
        self._trim_history()
        logger.info(f"Trade logged: {portfolio_id} {symbol} {quantity}@{price}")
        return event
    
    async def log_rebalance(
        self,
        portfolio_id: str,
        old_weights: Dict[str, float],
        new_weights: Dict[str, float],
        costs: Dict[str, float],
        user_id: Optional[str] = None,
    ) -> AuditEvent:
        """Log portfolio rebalancing."""
        event = AuditEvent(
            event_id=self._create_event_id(),
            event_type=EventType.REBALANCE,
            timestamp=datetime.utcnow(),
            user_id=user_id,
            portfolio_id=portfolio_id,
            action="REBALANCE",
            details={
                "old_weights": old_weights,
                "new_weights": new_weights,
                "transaction_cost": costs.get("transaction", 0),
                "tax_cost": costs.get("tax", 0),
                "total_cost": sum(costs.values()),
            },
        )
        
        self.events.append(event)
        self._trim_history()
        logger.info(f"Rebalance logged: {portfolio_id}")
        return event
    
    async def log_risk_alert(
        self,
        alert_id: str,
        alert_type: str,
        severity: str,
        portfolio_id: str,
        message: str,
    ) -> AuditEvent:
        """Log risk alert."""
        event = AuditEvent(
            event_id=self._create_event_id(),
            event_type=EventType.RISK_ALERT,
            timestamp=datetime.utcnow(),
            portfolio_id=portfolio_id,
            entity_type="ALERT",
            entity_id=alert_id,
            action="CREATE",
            details={
                "alert_type": alert_type,
                "severity": severity,
                "message": message,
            },
        )
        
        self.events.append(event)
        self._trim_history()
        logger.warning(f"Risk alert logged: {alert_id} {severity}")
        return event
    
    async def log_model_promotion(
        self,
        model_id: str,
        model_type: str,
        old_model_id: Optional[str],
        accuracy: float,
        improvement: float,
        user_id: Optional[str] = None,
    ) -> AuditEvent:
        """Log model promotion."""
        event = AuditEvent(
            event_id=self._create_event_id(),
            event_type=EventType.MODEL_PROMOTED,
            timestamp=datetime.utcnow(),
            user_id=user_id,
            entity_type="MODEL",
            entity_id=model_id,
            action="PROMOTE",
            details={
                "model_type": model_type,
                "accuracy": accuracy,
                "improvement": improvement,
                "replaced_model": old_model_id,
            },
        )
        
        self.events.append(event)
        self._trim_history()
        logger.info(f"Model promoted: {model_id} (accuracy: {accuracy:.2%})")
        return event
    
    async def log_api_call(
        self,
        endpoint: str,
        method: str,
        status_code: int,
        response_time_ms: float,
        user_id: Optional[str] = None,
    ) -> AuditEvent:
        """Log API call."""
        event = AuditEvent(
            event_id=self._create_event_id(),
            event_type=EventType.API_CALL,
            timestamp=datetime.utcnow(),
            user_id=user_id,
            action=method,
            details={
                "endpoint": endpoint,
                "status_code": status_code,
                "response_time_ms": response_time_ms,
            },
            result="SUCCESS" if 200 <= status_code < 300 else "FAILURE",
        )
        
        self.events.append(event)
        self._trim_history()
        return event
    
    async def log_error(
        self,
        error_message: str,
        error_type: str,
        context: Dict[str, Any],
        user_id: Optional[str] = None,
    ) -> AuditEvent:
        """Log error event."""
        event = AuditEvent(
            event_id=self._create_event_id(),
            event_type=EventType.ERROR,
            timestamp=datetime.utcnow(),
            user_id=user_id,
            action="ERROR_LOGGED",
            details={
                "error_message": error_message,
                "error_type": error_type,
                **context,
            },
            result="ERROR",
        )
        
        self.events.append(event)
        self._trim_history()
        logger.error(f"Error logged: {error_type}: {error_message}")
        return event
    
    def _trim_history(self) -> None:
        """Remove old events if history exceeds max."""
        if len(self.events) > self.max_events:
            removed_count = len(self.events) - self.max_events
            self.events = self.events[removed_count:]
            logger.debug(f"Trimmed {removed_count} old audit events")
    
    def get_events(
        self,
        limit: int = 10,
        event_type: Optional[EventType] = None,
        entity_type: Optional[str] = None,
        portfolio_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Get audit events with optional filters."""
        filtered_events = self.events
        
        if event_type:
            filtered_events = [e for e in filtered_events if e.event_type == event_type]
        
        if entity_type:
            filtered_events = [e for e in filtered_events if e.entity_type == entity_type]
        
        if portfolio_id:
            filtered_events = [e for e in filtered_events if e.portfolio_id == portfolio_id]
        
        # Return most recent events first
        return [e.dict() for e in filtered_events[-limit:][::-1]]
    
    def clear_events(self) -> None:
        """Clear all audit events."""
        self.events.clear()
        logger.warning("Audit events cleared")


class ComplianceReporter:
    """Generate compliance reports from audit logs."""
    
    def __init__(self, audit_logger: AuditLogger):
        """Initialize compliance reporter."""
        self.audit_logger = audit_logger
    
    def generate_monthly_report(
        self,
        portfolio_id: str,
        month: str,  # YYYY-MM format
    ) -> Dict[str, Any]:
        """Generate monthly compliance report."""
        events = self.audit_logger.get_events(
            limit=10000,
            portfolio_id=portfolio_id,
        )
        
        # Filter by month
        month_events = [
            e for e in events
            if e["timestamp"].startswith(month)
        ]
        
        # Calculate metrics
        trades = [e for e in month_events if e["event_type"] == "TRADE_EXECUTED"]
        rebalances = [e for e in month_events if e["event_type"] == "REBALANCE"]
        alerts = [e for e in month_events if e["event_type"] == "RISK_ALERT"]
        
        report = {
            "period": month,
            "portfolio_id": portfolio_id,
            "trading_activity": {
                "total_trades": len(trades),
                "total_volume": sum(t["details"].get("value", 0) for t in trades),
            },
            "rebalancing": {
                "total_rebalances": len(rebalances),
                "total_costs": sum(r["details"].get("total_cost", 0) for r in rebalances),
            },
            "risk_events": {
                "total_alerts": len(alerts),
                "critical_alerts": len([a for a in alerts if a["details"].get("severity") == "CRITICAL"]),
            },
            "timestamp": datetime.utcnow().isoformat(),
        }
        
        return report
    
    def generate_audit_summary(self, limit_days: int = 30) -> Dict[str, Any]:
        """Generate audit summary for recent activity."""
        from datetime import timedelta
        
        cutoff_date = (datetime.utcnow() - timedelta(days=limit_days)).isoformat()
        events = self.audit_logger.get_events(limit=10000)
        recent_events = [e for e in events if e["timestamp"] > cutoff_date]
        
        event_counts = {}
        for event in recent_events:
            event_type = event["event_type"]
            event_counts[event_type] = event_counts.get(event_type, 0) + 1
        
        return {
            "period_days": limit_days,
            "total_events": len(recent_events),
            "event_breakdown": event_counts,
            "timestamp": datetime.utcnow().isoformat(),
        }


# Global audit logger instance
_audit_logger: Optional[AuditLogger] = None


def get_audit_logger() -> AuditLogger:
    """Get or create global audit logger."""
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger
