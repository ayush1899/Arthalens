"""Liveness, readiness and health endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import settings
from app.core.indian import now_utc

router = APIRouter()


@router.get("/health/live")
def liveness() -> dict:
    return {"status": "alive", "time": now_utc().isoformat()}


@router.get("/health/ready")
def readiness(response: Response, db: Session = Depends(get_db)) -> dict:
    checks: dict[str, str] = {}
    ok = True
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error: {exc}"
        ok = False

    try:
        import redis  # local import; optional at runtime

        client = redis.from_url(settings.redis_url, socket_connect_timeout=1)
        client.ping()
        checks["redis"] = "ok"
    except Exception as exc:
        # Redis is used for background jobs/cache; API can serve without it (degraded).
        checks["redis"] = f"unavailable: {exc}"

    if not ok:
        response.status_code = 503
    return {"status": "ready" if ok else "not_ready", "checks": checks}


@router.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "product": settings.product_name,
        "environment": settings.environment.value,
        "data_mode": settings.effective_data_mode.value,
        "time": now_utc().isoformat(),
    }
