"""Append-only audit logging helper."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.indian import now_utc
from app.models.user import AuditLog


def record_audit(
    db: Session,
    *,
    action: str,
    actor_id: str | None = None,
    actor_email: str = "",
    target_type: str = "",
    target_id: str = "",
    ip_address: str = "",
    meta: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor_id,
        actor_email=actor_email,
        action=action,
        target_type=target_type,
        target_id=target_id,
        ip_address=ip_address,
        meta=meta or {},
        created_at=now_utc(),
    )
    db.add(entry)
    return entry
