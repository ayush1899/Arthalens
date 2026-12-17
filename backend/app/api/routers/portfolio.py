"""Portfolio CRUD, transactions, CSV import and analytics (per-user)."""

from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.errors import NotFoundError
from app.models.portfolio import Portfolio, PortfolioTransaction
from app.models.user import User
from app.schemas.portfolio import PortfolioCreate, TransactionCreate
from app.services import portfolio_service

router = APIRouter()

MAX_IMPORT_ROWS = 5000
MAX_IMPORT_BYTES = 2 * 1024 * 1024


def _owned(db: Session, portfolio_id: str, user: User) -> Portfolio:
    p = db.get(Portfolio, portfolio_id)
    if not p or p.user_id != user.id:
        # 404 (not 403) so IDs of other users' portfolios are not confirmed
        raise NotFoundError("Portfolio not found.")
    return p


@router.get("")
def list_portfolios(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    rows = db.scalars(select(Portfolio).where(Portfolio.user_id == user.id))
    return [{"id": p.id, "name": p.name, "benchmark": p.benchmark, "notes": p.notes} for p in rows]


@router.post("", status_code=201)
def create_portfolio(
    payload: PortfolioCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    p = Portfolio(user_id=user.id, name=payload.name, benchmark=payload.benchmark, notes=payload.notes)
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"id": p.id, "name": p.name, "benchmark": p.benchmark, "notes": p.notes}


@router.get("/{portfolio_id}")
def get_portfolio(portfolio_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    p = _owned(db, portfolio_id, user)
    return portfolio_service.analyze(db, p)


@router.delete("/{portfolio_id}")
def delete_portfolio(portfolio_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    p = _owned(db, portfolio_id, user)
    db.delete(p)
    db.commit()
    return {"status": "deleted"}


@router.post("/{portfolio_id}/transactions", status_code=201)
def add_transaction(
    portfolio_id: str,
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    p = _owned(db, portfolio_id, user)
    t = PortfolioTransaction(
        portfolio_id=p.id,
        symbol=payload.symbol.upper(),
        exchange=payload.exchange,
        txn_type=payload.txn_type,
        quantity=payload.quantity,
        price=payload.price,
        fees=payload.fees,
        ratio_from=payload.ratio_from,
        ratio_to=payload.ratio_to,
        trade_date=payload.trade_date,
        notes=payload.notes,
    )
    db.add(t)
    db.commit()
    return {"status": "added", "transaction_id": t.id}


@router.get("/{portfolio_id}/transactions")
def list_transactions(
    portfolio_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[dict]:
    p = _owned(db, portfolio_id, user)
    rows = db.scalars(
        select(PortfolioTransaction)
        .where(PortfolioTransaction.portfolio_id == p.id)
        .order_by(PortfolioTransaction.trade_date)
    )
    return [
        {
            "id": t.id,
            "symbol": t.symbol,
            "txn_type": t.txn_type,
            "quantity": float(t.quantity),
            "price": float(t.price),
            "fees": float(t.fees),
            "trade_date": t.trade_date.isoformat(),
        }
        for t in rows
    ]


@router.post("/{portfolio_id}/import")
async def import_csv(
    portfolio_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Import transactions from CSV.

    Columns: symbol, exchange, txn_type, quantity, price, fees, trade_date (YYYY-MM-DD)
    """
    p = _owned(db, portfolio_id, user)
    raw = await file.read()
    if len(raw) > MAX_IMPORT_BYTES:
        from app.core.errors import AppError

        raise AppError("File too large (max 2MB).")
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    required = {"symbol", "txn_type", "quantity", "price", "trade_date"}
    if not reader.fieldnames or not required.issubset({f.strip() for f in reader.fieldnames}):
        from app.core.errors import AppError

        raise AppError(f"CSV must contain columns: {sorted(required)}")

    added, errors = 0, []
    for i, row in enumerate(reader, start=2):
        if added >= MAX_IMPORT_ROWS:
            errors.append(f"Row limit {MAX_IMPORT_ROWS} reached.")
            break
        try:
            ttype = row["txn_type"].strip().lower()
            if ttype not in {"buy", "sell", "dividend", "split", "bonus"}:
                raise ValueError(f"invalid txn_type '{ttype}'")
            db.add(
                PortfolioTransaction(
                    portfolio_id=p.id,
                    symbol=row["symbol"].strip().upper(),
                    exchange=(row.get("exchange") or "NSE").strip().upper(),
                    txn_type=ttype,
                    quantity=float(row["quantity"]),
                    price=float(row["price"]),
                    fees=float(row.get("fees") or 0),
                    trade_date=date.fromisoformat(row["trade_date"].strip()),
                )
            )
            added += 1
        except Exception as exc:
            errors.append(f"Row {i}: {exc}")
    db.commit()
    return {"imported": added, "errors": errors[:50]}
