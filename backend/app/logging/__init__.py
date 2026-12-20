"""
Logging Module - Complete audit trail and compliance logging for Phase 9

Records:
- Signal generation
- Trade execution
- Portfolio rebalancing
- Risk alerts
- Model promotions
- Compliance events
"""

from .audit import AuditLogger, ComplianceReporter

__all__ = ["AuditLogger", "ComplianceReporter"]
