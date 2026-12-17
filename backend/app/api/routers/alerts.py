"""User alerts (price/volume/filing/news/risk). Evaluated by the worker."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.errors import NotFoundError
from app.models.portfolio import Alert
from app.models.user import User
from app.schemas.portfolio import AlertCreate
from app.services.alert_service import evaluate_alert

router = APIRouter()


def _out(a: Alert) -> dict:
    return {
        "id": a.id,
        "alert_type": a.alert_type,
        "symbol": a.symbol,
        "exchange": a.exchange,
        "condition": a.condition,
        "is_active": a.is_active,
        "trigger_count": a.trigger_count,
        "last_triggered_at": a.last_triggered_at.isoformat() if a.last_triggered_at else None,
        "delivery": a.delivery,
    }


@router.get("")
def list_alerts(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    rows = db.scalars(select(Alert).where(Alert.user_id == user.id))
    return [_out(a) for a in rows]


@router.post("", status_code=201)
def create_alert(
    payload: AlertCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    a = Alert(
        user_id=user.id,
        alert_type=payload.alert_type,
        symbol=payload.symbol.upper(),
        exchange=payload.exchange.upper(),
        condition=payload.condition,
        delivery=payload.delivery,
    )
    db.add(a)
    db.commit()
    db.refresh(a)
    return _out(a)


@router.post("/{alert_id}/test")
def test_alert(alert_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    a = db.get(Alert, alert_id)
    if not a or a.user_id != user.id:
        raise NotFoundError("Alert not found.")
    triggered, detail = evaluate_alert(a)
    return {"triggered": triggered, "detail": detail}


@router.delete("/{alert_id}")
def delete_alert(alert_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    a = db.get(Alert, alert_id)
    if not a or a.user_id != user.id:
        raise NotFoundError("Alert not found.")
    db.delete(a)
    db.commit()
    return {"status": "deleted"}
