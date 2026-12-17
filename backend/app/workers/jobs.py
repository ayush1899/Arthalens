"""Background job logic as plain, testable functions.

Celery tasks (in ``tasks.py``) are thin wrappers around these. Keeping the logic
here means it can be unit-tested without a broker and reused by the scheduler.
All ingestion is idempotent and recorded in ``ingestion_runs``.
"""

from __future__ import annotations

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.indian import now_utc
from app.core.logging import get_logger
from app.models.ops import IngestionRun, ProviderHealth
from app.models.portfolio import Alert
from app.providers.registry import get_registry
from app.services import news_service
from app.services.alert_service import evaluate_alert

log = get_logger("worker")


def ingest_news_job() -> dict:
    registry = get_registry()
    with SessionLocal() as db:
        run = IngestionRun(
            provider_name=registry.news.name,
            job="news.ingest",
            status="running",
            started_at=now_utc(),
        )
        db.add(run)
        db.commit()
        try:
            written = news_service.ingest_from_provider(db)
            run.status = "success"
            run.records_written = written
            run.finished_at = now_utc()
            db.commit()
            log.info("news_ingested", written=written)
            return {"status": "success", "written": written}
        except Exception as exc:
            run.status = "failed"
            run.error = str(exc)[:500]
            run.finished_at = now_utc()
            db.commit()
            log.error("news_ingest_failed", error=str(exc))
            return {"status": "failed", "error": str(exc)}


def refresh_provider_health_job() -> dict:
    registry = get_registry()
    health = registry.all_health()
    with SessionLocal() as db:
        for kind, info in health.items():
            row = db.scalar(select(ProviderHealth).where(ProviderHealth.provider_name == info["provider"]))
            if not row:
                row = ProviderHealth(provider_name=info["provider"], kind=kind)
                db.add(row)
            row.mode = info["mode"]
            row.status = "up" if info["healthy"] else "down"
            if info["healthy"]:
                row.last_success_at = now_utc()
            else:
                row.last_error_at = now_utc()
        db.commit()
    return {"status": "ok", "providers": len(health)}


def evaluate_alerts_job() -> dict:
    triggered = 0
    with SessionLocal() as db:
        alerts = db.scalars(select(Alert).where(Alert.is_active.is_(True))).all()
        for alert in alerts:
            fired, _detail = evaluate_alert(alert)
            if fired:
                alert.last_triggered_at = now_utc()
                alert.trigger_count += 1
                triggered += 1
        db.commit()
    log.info("alerts_evaluated", total=len(alerts), triggered=triggered)
    return {"status": "ok", "triggered": triggered}
