"""Admin console endpoints (admin role required)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.core.errors import NotFoundError
from app.core.indian import now_utc
from app.models.market import MarketCalendar
from app.models.news import NewsSource
from app.models.ops import DataQualityEvent, IngestionRun, ProviderHealth
from app.models.user import (
    AuditLog,
    DataCorrection,
    FeatureFlag,
    Role,
    User,
)
from app.providers.registry import get_registry
from app.services.audit import record_audit

router = APIRouter()


@router.get("/providers")
def providers(user: User = Depends(require_admin)) -> dict:
    return get_registry().all_health()


@router.get("/health")
def system_health(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> dict:
    return {
        "providers": get_registry().all_health(),
        "counts": {
            "users": db.scalar(select(func.count()).select_from(User)) or 0,
            "ingestion_runs": db.scalar(select(func.count()).select_from(IngestionRun)) or 0,
            "data_quality_events": db.scalar(select(func.count()).select_from(DataQualityEvent)) or 0,
        },
    }


@router.get("/provider-health")
def provider_health(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[dict]:
    rows = db.scalars(select(ProviderHealth))
    return [
        {
            "provider_name": r.provider_name,
            "kind": r.kind,
            "mode": r.mode,
            "status": r.status,
            "circuit_state": r.circuit_state,
            "quota_used": r.quota_used,
            "quota_limit": r.quota_limit,
            "last_success_at": r.last_success_at.isoformat() if r.last_success_at else None,
            "last_error": r.last_error,
        }
        for r in rows
    ]


@router.get("/ingestion-runs")
def ingestion_runs(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[dict]:
    rows = db.scalars(select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(100))
    return [
        {
            "id": r.id,
            "provider_name": r.provider_name,
            "job": r.job,
            "status": r.status,
            "records_written": r.records_written,
            "duplicates_skipped": r.duplicates_skipped,
            "error": r.error,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        }
        for r in rows
    ]


@router.get("/data-quality")
def data_quality(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[dict]:
    rows = db.scalars(select(DataQualityEvent).order_by(DataQualityEvent.created_at.desc()).limit(100))
    return [
        {
            "id": r.id,
            "provider_name": r.provider_name,
            "severity": r.severity,
            "rule": r.rule,
            "message": r.message,
            "resolved": r.resolved,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


# ---- feature flags ----
class FlagUpdate(BaseModel):
    enabled: bool


@router.get("/feature-flags")
def list_flags(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[dict]:
    return [{"key": f.key, "enabled": f.enabled, "description": f.description} for f in db.scalars(select(FeatureFlag))]


@router.put("/feature-flags/{key}")
def set_flag(
    key: str,
    payload: FlagUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> dict:
    flag = db.get(FeatureFlag, key)
    old = flag.enabled if flag else None
    if not flag:
        flag = FeatureFlag(key=key, enabled=payload.enabled)
        db.add(flag)
    else:
        flag.enabled = payload.enabled
    record_audit(
        db,
        action="admin.feature_flag",
        actor_id=user.id,
        actor_email=user.email,
        target_type="feature_flag",
        target_id=key,
        meta={"old": old, "new": payload.enabled},
    )
    db.commit()
    return {"key": key, "enabled": flag.enabled}


# ---- news source tiers ----
class TierUpdate(BaseModel):
    tier: int = Field(ge=1, le=3)


@router.get("/news-sources")
def news_sources(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[dict]:
    return [
        {"id": s.id, "name": s.name, "domain": s.domain, "tier": s.tier, "is_primary": s.is_primary}
        for s in db.scalars(select(NewsSource))
    ]


@router.put("/news-sources/{source_id}/tier")
def set_tier(
    source_id: int,
    payload: TierUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> dict:
    src = db.get(NewsSource, source_id)
    if not src:
        raise NotFoundError("Source not found.")
    old = src.tier
    src.tier = payload.tier
    record_audit(
        db,
        action="admin.news_tier",
        actor_id=user.id,
        actor_email=user.email,
        target_type="news_source",
        target_id=str(source_id),
        meta={"old": old, "new": payload.tier},
    )
    db.commit()
    return {"id": source_id, "tier": src.tier}


# ---- market calendar ----
class CalendarEntry(BaseModel):
    exchange_code: str = "NSE"
    session_date: date
    is_trading_day: bool = True
    session_type: str = "normal"
    open_time: str = "09:15"
    close_time: str = "15:30"
    description: str = ""
    source_url: str = ""


@router.get("/calendar")
def get_calendar(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[dict]:
    rows = db.scalars(select(MarketCalendar).order_by(MarketCalendar.session_date.desc()).limit(200))
    return [
        {
            "exchange_code": r.exchange_code,
            "session_date": r.session_date.isoformat(),
            "is_trading_day": r.is_trading_day,
            "session_type": r.session_type,
            "description": r.description,
        }
        for r in rows
    ]


@router.post("/calendar")
def upsert_calendar(entry: CalendarEntry, db: Session = Depends(get_db), user: User = Depends(require_admin)) -> dict:
    existing = db.scalar(
        select(MarketCalendar).where(
            MarketCalendar.exchange_code == entry.exchange_code,
            MarketCalendar.session_date == entry.session_date,
        )
    )
    if existing:
        for k, v in entry.model_dump().items():
            setattr(existing, k, v)
    else:
        db.add(MarketCalendar(**entry.model_dump()))
    record_audit(
        db,
        action="admin.calendar_upsert",
        actor_id=user.id,
        actor_email=user.email,
        target_type="market_calendar",
        target_id=entry.session_date.isoformat(),
    )
    db.commit()
    return {"status": "saved"}


# ---- data corrections ledger ----
class CorrectionIn(BaseModel):
    entity_type: str
    entity_id: str
    field: str
    old_value: str = ""
    new_value: str = ""
    reason: str = Field(min_length=3)
    source_evidence_url: str = ""


@router.post("/corrections")
def create_correction(
    payload: CorrectionIn, db: Session = Depends(get_db), user: User = Depends(require_admin)
) -> dict:
    row = DataCorrection(
        admin_id=user.id,
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        field=payload.field,
        old_value=payload.old_value,
        new_value=payload.new_value,
        reason=payload.reason,
        source_evidence_url=payload.source_evidence_url,
        created_at=now_utc(),
    )
    db.add(row)
    db.commit()
    return {"status": "recorded", "id": row.id}


@router.get("/corrections")
def list_corrections(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[dict]:
    rows = db.scalars(select(DataCorrection).order_by(DataCorrection.created_at.desc()).limit(200))
    return [
        {
            "id": r.id,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "field": r.field,
            "old_value": r.old_value,
            "new_value": r.new_value,
            "reason": r.reason,
            "admin_id": r.admin_id,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


# ---- users / roles ----
@router.get("/users")
def list_users(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[dict]:
    return [
        {
            "id": u.id,
            "email": u.email,
            "roles": u.role_names,
            "is_active": u.is_active,
            "is_email_verified": u.is_email_verified,
        }
        for u in db.scalars(select(User).limit(500))
    ]


class RoleUpdate(BaseModel):
    roles: list[str]


@router.put("/users/{user_id}/roles")
def set_roles(
    user_id: str,
    payload: RoleUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> dict:
    target = db.get(User, user_id)
    if not target:
        raise NotFoundError("User not found.")
    roles = list(db.scalars(select(Role).where(Role.name.in_(payload.roles))))
    old = target.role_names
    target.roles = roles
    record_audit(
        db,
        action="admin.set_roles",
        actor_id=user.id,
        actor_email=user.email,
        target_type="user",
        target_id=user_id,
        meta={"old": old, "new": payload.roles},
    )
    db.commit()
    return {"id": user_id, "roles": target.role_names}


@router.get("/audit-logs")
def audit_logs(db: Session = Depends(get_db), user: User = Depends(require_admin)) -> list[dict]:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200))
    return [
        {
            "id": r.id,
            "actor_email": r.actor_email,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "meta": r.meta,
        }
        for r in rows
    ]
