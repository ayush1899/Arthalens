"""Paper-trading endpoints (no real-money execution)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.disclaimers import GENERAL
from app.models.paper import PaperOrder
from app.models.user import User
from app.services import paper_service

router = APIRouter()


class OrderRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"
    side: str = Field(pattern="^(buy|sell)$")
    order_type: str = Field(pattern="^(market|limit)$")
    quantity: float = Field(gt=0, le=1e12, allow_inf_nan=False)
    limit_price: float | None = Field(default=None, gt=0)
    journal_note: str = ""
    enforce_market_hours: bool = True


class ChargesPreviewRequest(BaseModel):
    side: str = Field(pattern="^(buy|sell)$")
    quantity: float = Field(gt=0, le=1e12, allow_inf_nan=False)
    price: float = Field(gt=0, le=1e12, allow_inf_nan=False)


@router.get("/account")
def account(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    return paper_service.positions(db, user)


@router.post("/preview")
def preview(req: ChargesPreviewRequest, user: User = Depends(get_current_user)) -> dict:
    ch = paper_service.compute_charges(req.side, req.quantity, req.price)
    return {
        "turnover": round(req.quantity * req.price, 2),
        "charges": ch.__dict__,
        "note": "Charges are a configurable demo approximation of Indian equity-delivery costs.",
    }


@router.post("/orders", status_code=201)
def place_order(
    req: OrderRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    key = idempotency_key or uuid.uuid4().hex
    order = paper_service.place_order(
        db,
        user,
        symbol=req.symbol,
        exchange=req.exchange,
        side=req.side,
        order_type=req.order_type,
        quantity=req.quantity,
        limit_price=req.limit_price,
        idempotency_key=key,
        enforce_market_hours=req.enforce_market_hours,
        journal_note=req.journal_note,
    )
    return _order_out(order)


@router.get("/orders")
def list_orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    acct = paper_service.get_or_create_account(db, user)
    rows = db.scalars(select(PaperOrder).where(PaperOrder.account_id == acct.id).order_by(PaperOrder.created_at.desc()))
    return [_order_out(o) for o in rows]


@router.get("/report")
def report(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    data = paper_service.strategy_report(db, user)
    data["disclaimer"] = GENERAL
    return data


def _order_out(o: PaperOrder) -> dict:
    return {
        "id": o.id,
        "symbol": o.symbol,
        "exchange": o.exchange,
        "side": o.side,
        "order_type": o.order_type,
        "quantity": float(o.quantity),
        "limit_price": float(o.limit_price) if o.limit_price else None,
        "status": o.status,
        "filled_qty": float(o.filled_qty),
        "avg_fill_price": float(o.avg_fill_price) if o.avg_fill_price else None,
        "charges": o.charges,
        "total_charges": float(o.total_charges),
        "reject_reason": o.reject_reason,
        "journal_note": o.journal_note,
        "created_at": o.created_at.isoformat() if o.created_at else None,
    }


@router.get("/reconciliation")
def reconciliation(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    return paper_service.reconcile(db, user)
