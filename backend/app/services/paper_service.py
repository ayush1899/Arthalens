"""Paper-trading engine: charges, slippage, fills, positions and P&L.

No real-money execution. Charge and slippage models are deterministic and
unit-tested; they approximate Indian equity-delivery costs and are configurable.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.core.indian import now_utc
from app.models.paper import PaperAccount, PaperFill, PaperOrder
from app.models.user import User
from app.providers.registry import get_registry

# Configurable demo charge model (equity delivery). Values are illustrative.
CHARGES = {
    "brokerage_pct": 0.0,  # many discount brokers: zero delivery brokerage
    "brokerage_flat_cap": 20.0,
    "stt_pct": 0.1,  # 0.1% buy and sell (delivery)
    "exchange_txn_pct": 0.00325,
    "sebi_per_crore": 10.0,
    "gst_pct": 18.0,  # on (brokerage + exchange txn)
    "stamp_pct_buy": 0.015,
}
SLIPPAGE_BPS = 5.0  # market-order slippage in basis points
PARTIAL_FILL_THRESHOLD = 100.0  # qty above which we simulate a partial fill


@dataclass
class ChargeBreakdown:
    brokerage: float
    stt: float
    exchange_txn: float
    sebi: float
    gst: float
    stamp_duty: float
    total: float


def compute_charges(side: str, quantity: float, price: float) -> ChargeBreakdown:
    turnover = quantity * price
    brokerage = min(turnover * CHARGES["brokerage_pct"] / 100.0, CHARGES["brokerage_flat_cap"])
    stt = turnover * CHARGES["stt_pct"] / 100.0
    exch = turnover * CHARGES["exchange_txn_pct"] / 100.0
    sebi = turnover * CHARGES["sebi_per_crore"] / 1e7
    gst = (brokerage + exch) * CHARGES["gst_pct"] / 100.0
    stamp = turnover * CHARGES["stamp_pct_buy"] / 100.0 if side == "buy" else 0.0
    total = brokerage + stt + exch + sebi + gst + stamp
    return ChargeBreakdown(
        brokerage=round(brokerage, 2),
        stt=round(stt, 2),
        exchange_txn=round(exch, 4),
        sebi=round(sebi, 4),
        gst=round(gst, 4),
        stamp_duty=round(stamp, 4),
        total=round(total, 2),
    )


def apply_slippage(side: str, ltp: float, order_type: str) -> float:
    if order_type != "market":
        return ltp
    adj = ltp * SLIPPAGE_BPS / 10000.0
    return round(ltp + adj, 2) if side == "buy" else round(ltp - adj, 2)


@dataclass
class FillPlan:
    status: str  # filled|partial|rejected|pending
    fills: list[tuple[float, float]]  # (qty, price)
    reason: str = ""


def simulate_fill(side: str, order_type: str, quantity: float, limit_price: float | None, ltp: float) -> FillPlan:
    if order_type == "market":
        fill_price = apply_slippage(side, ltp, "market")
        if quantity > PARTIAL_FILL_THRESHOLD:
            first = round(quantity * 0.6)
            return FillPlan("partial", [(first, fill_price), (quantity - first, fill_price)])
        return FillPlan("filled", [(quantity, fill_price)])

    # limit order
    if limit_price is None:
        return FillPlan("rejected", [], reason="limit order requires a limit price")
    if side == "buy" and limit_price >= ltp:
        return FillPlan("filled", [(quantity, min(limit_price, ltp))])
    if side == "sell" and limit_price <= ltp:
        return FillPlan("filled", [(quantity, max(limit_price, ltp))])
    return FillPlan("pending", [], reason="limit not marketable; order rests")


def get_or_create_account(db: Session, user: User) -> PaperAccount:
    acct = db.scalar(select(PaperAccount).where(PaperAccount.user_id == user.id))
    if not acct:
        acct = PaperAccount(user_id=user.id)
        db.add(acct)
        db.commit()
        db.refresh(acct)
    return acct


def place_order(
    db: Session,
    user: User,
    *,
    symbol: str,
    exchange: str,
    side: str,
    order_type: str,
    quantity: float,
    limit_price: float | None,
    idempotency_key: str,
    enforce_market_hours: bool = True,
    journal_note: str = "",
) -> PaperOrder:
    acct = get_or_create_account(db, user)

    existing = db.scalar(
        select(PaperOrder).where(
            PaperOrder.account_id == acct.id,
            PaperOrder.idempotency_key == idempotency_key,
        )
    )
    if existing:
        raise ConflictError("Duplicate order (idempotency key already used).", details={"order_id": existing.id})

    registry = get_registry()
    quote = registry.market.get_quote(symbol, exchange)
    if not quote:
        raise NotFoundError(f"No quote for {symbol}.")

    status = registry.market.get_market_status(exchange)
    order = PaperOrder(
        account_id=acct.id,
        idempotency_key=idempotency_key,
        symbol=symbol.upper(),
        exchange=exchange.upper(),
        side=side,
        order_type=order_type,
        quantity=quantity,
        limit_price=limit_price,
        journal_note=journal_note,
    )

    if enforce_market_hours and order_type == "market" and status.state not in {"open"}:
        order.status = "rejected"
        order.reject_reason = f"Market is {status.state}; market orders accepted only when open."
        db.add(order)
        db.commit()
        db.refresh(order)
        return order

    plan = simulate_fill(side, order_type, quantity, limit_price, quote.last_price)
    order.status = plan.status
    order.reject_reason = plan.reason

    if plan.fills:
        total_qty = 0.0
        total_value = 0.0
        total_charges = 0.0
        charge_detail = {}
        for qty, price in plan.fills:
            fill = PaperFill(
                order=order,
                quantity=qty,
                price=price,
                slippage=round(abs(price - quote.last_price), 4),
                filled_at=now_utc(),
            )
            db.add(fill)
            ch = compute_charges(side, qty, price)
            total_qty += qty
            total_value += qty * price
            total_charges += ch.total
            charge_detail = ch.__dict__
        order.filled_qty = total_qty
        order.avg_fill_price = round(total_value / total_qty, 2) if total_qty else None
        order.charges = charge_detail
        order.total_charges = round(total_charges, 2)

        # update cash (buys reduce cash, sells increase)
        cash_delta = -(total_value + total_charges) if side == "buy" else (total_value - total_charges)
        acct.cash_balance = float(acct.cash_balance) + cash_delta

    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def positions(db: Session, user: User) -> dict:
    acct = get_or_create_account(db, user)
    orders = db.scalars(
        select(PaperOrder).where(PaperOrder.account_id == acct.id, PaperOrder.status.in_(["filled", "partial"]))
    )
    book: dict[str, dict] = {}
    for o in orders:
        pos = book.setdefault(o.symbol, {"symbol": o.symbol, "quantity": 0.0, "cost": 0.0})
        signed = float(o.filled_qty) * (1 if o.side == "buy" else -1)
        pos["quantity"] += signed
        if o.side == "buy":
            pos["cost"] += float(o.filled_qty) * float(o.avg_fill_price or 0)

    registry = get_registry()
    out = []
    total_value = 0.0
    for sym, pos in book.items():
        if abs(pos["quantity"]) < 1e-9:
            continue
        quote = registry.market.get_quote(sym)
        ltp = quote.last_price if quote else 0.0
        mv = pos["quantity"] * ltp
        total_value += mv
        out.append(
            {
                "symbol": sym,
                "quantity": round(pos["quantity"], 4),
                "avg_cost": round(pos["cost"] / pos["quantity"], 2) if pos["quantity"] else 0.0,
                "last_price": ltp,
                "market_value": round(mv, 2),
            }
        )
    return {
        "account_id": acct.id,
        "cash_balance": round(float(acct.cash_balance), 2),
        "positions": out,
        "equity": round(float(acct.cash_balance) + total_value, 2),
        "starting_cash": round(float(acct.starting_cash), 2),
    }


def strategy_report(db: Session, user: User) -> dict:
    acct = get_or_create_account(db, user)
    orders = list(db.scalars(select(PaperOrder).where(PaperOrder.account_id == acct.id)))
    filled = [o for o in orders if o.status in {"filled", "partial"}]
    total_charges = sum(float(o.total_charges) for o in filled)
    buys = [o for o in filled if o.side == "buy"]
    sells = [o for o in filled if o.side == "sell"]
    return {
        "orders_total": len(orders),
        "orders_filled": len(filled),
        "orders_rejected": sum(1 for o in orders if o.status == "rejected"),
        "buy_count": len(buys),
        "sell_count": len(sells),
        "total_charges_paid": round(total_charges, 2),
        "equity": positions(db, user)["equity"],
    }
