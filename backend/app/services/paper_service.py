"""Paper-trading engine: charges, slippage, fills, positions and P&L.

No real-money execution. Charge and slippage models are deterministic and
unit-tested; they approximate Indian equity-delivery costs and are configurable.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, StaleDataError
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
        # Serialize first-account creation on the existing parent row.
        db.execute(update(User).where(User.id == user.id).values(id=User.id))
        acct = db.scalar(select(PaperAccount).where(PaperAccount.user_id == user.id))
        if acct:
            return acct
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
    if (
        not math.isfinite(quantity)
        or quantity <= 0
        or quantity > 1e12
        or round(quantity, 4) != quantity
        or side not in ("buy", "sell")
        or order_type not in ("market", "limit")
        or (limit_price is not None and (not math.isfinite(limit_price) or not 0 < limit_price <= 1e12))
    ):
        raise ConflictError("Invalid paper order.")
    symbol, exchange = symbol.upper(), exchange.upper()
    acct = get_or_create_account(db, user)
    # Serialize account updates, including on SQLite where FOR UPDATE is ignored.
    db.execute(update(PaperAccount).where(PaperAccount.id == acct.id).values(cash_balance=PaperAccount.cash_balance))
    db.refresh(acct)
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

    if _quote_issue(quote, symbol, exchange):
        raise StaleDataError("A valid, current quote is required for a simulated fill.")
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
    held = db.scalars(
        select(PaperOrder).where(
            PaperOrder.account_id == acct.id,
            PaperOrder.symbol == symbol,
            PaperOrder.exchange == exchange,
            PaperOrder.status.in_(["filled", "partial"]),
        )
    )
    available = sum(o.filled_qty if o.side == "buy" else -o.filled_qty for o in held)
    required = sum(q * p + compute_charges(side, q, p).total for q, p in plan.fills)
    if side == "sell" and Decimal(str(quantity)) > available:
        plan = FillPlan("rejected", [], "Insufficient paper holdings.")
    elif side == "buy" and required > float(acct.cash_balance) + 1e-9:
        plan = FillPlan("rejected", [], "Insufficient paper cash including charges.")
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
            for key, amount in ch.__dict__.items():
                charge_detail[key] = round(charge_detail.get(key, 0) + amount, 4)
        order.filled_qty = total_qty
        order.avg_fill_price = round(total_value / total_qty, 4) if total_qty else None
        order.charges = charge_detail
        order.total_charges = round(total_charges, 2)

        # update cash (buys reduce cash, sells increase)
        turnover = sum(Decimal(str(round(q, 4))) * Decimal(str(round(p, 4))) for q, p in plan.fills)
        cash_delta = (turnover if side == "sell" else -turnover) - Decimal(str(order.total_charges))
        acct.cash_balance = round(acct.cash_balance + cash_delta, 2)

    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def _quote_issue(quote, symbol, exchange):
    if not quote:
        return "missing"
    if (
        quote.symbol.upper() != symbol
        or quote.exchange.upper() != exchange
        or not math.isfinite(quote.last_price)
        or quote.last_price < 0.01
        or not quote.market_ts.tzinfo
    ):
        return "invalid"
    age = (now_utc() - quote.market_ts).total_seconds()
    if (
        quote.provenance.is_stale
        or quote.provenance.quality != "ok"
        or (quote.provenance.mode != "DEMO" and not -60 <= age <= 900)
    ):
        return "stale"
    return None


def _replay(db, acct):
    """Rebuild cash and weighted average holdings from fills, checking stored order totals independently."""
    orders = list(db.scalars(select(PaperOrder).where(PaperOrder.account_id == acct.id)))
    fills = db.execute(
        select(PaperFill, PaperOrder).join(PaperOrder).where(PaperOrder.account_id == acct.id).order_by(PaperFill.id)
    )
    cash = Decimal(acct.starting_cash)
    book = {}
    totals = {}
    problems = []
    preceding = None
    for fill, order in fills:
        if preceding != order.id:
            cash = round(cash, 2)
            preceding = order.id
        key = (order.symbol, order.exchange)
        position = book.setdefault(
            key, dict.fromkeys(("quantity", "cost", "realized", "charges", "slippage"), Decimal(0))
        )
        value = fill.quantity * fill.price
        charge = Decimal(str(compute_charges(order.side, float(fill.quantity), float(fill.price)).total))
        aggregate = totals.setdefault(order.id, [Decimal(0), Decimal(0), Decimal(0)])
        aggregate[0] += fill.quantity
        aggregate[1] += value
        aggregate[2] += charge
        position["charges"] += charge
        position["slippage"] += fill.slippage * fill.quantity
        if order.side == "buy":
            position["quantity"] += fill.quantity
            position["cost"] += value + charge
            cash -= value + charge
        else:
            if fill.quantity > position["quantity"]:
                problems.append("oversell:" + order.id)
            cost = position["cost"] * fill.quantity / position["quantity"] if position["quantity"] else Decimal(0)
            position["cost"] -= cost
            position["quantity"] -= fill.quantity
            position["realized"] += value - charge - cost
            cash += value - charge
    for order in orders:
        quantity, value, charges = totals.get(order.id, (0, 0, 0))
        if (
            quantity != order.filled_qty
            or charges != order.total_charges
            or bool(quantity) != (order.status in ("partial", "filled"))
            or (quantity and abs(value / quantity - (order.avg_fill_price or 0)) > Decimal("0.005"))
        ):
            problems.append("fill_mismatch:" + order.id)
    cash = round(cash, 2)
    delta = cash - acct.cash_balance
    if abs(delta) > Decimal("0.005"):
        problems.append("cash_mismatch")
    return book, {
        "valid": not problems,
        "issues": problems,
        "replayed_cash": round(float(cash), 2),
        "cash_difference": round(float(delta), 4),
    }


def reconcile(db: Session, user: User) -> dict:
    return _replay(db, get_or_create_account(db, user))[1]


def positions(db: Session, user: User) -> dict:
    acct = get_or_create_account(db, user)
    book, audit = _replay(db, acct)
    market = get_registry().market
    out = []
    attribution = []
    total = Decimal(0)
    realized = Decimal(0)
    unrealized = Decimal(0)
    complete = True
    for (symbol, exchange), pos in book.items():
        qty = pos["quantity"]
        realized += pos["realized"]
        detail = {
            "symbol": symbol,
            "exchange": exchange,
            "realized_pnl": round(float(pos["realized"]), 2),
            "charges": round(float(pos["charges"]), 2),
            "slippage": round(float(pos["slippage"]), 2),
        }
        attribution.append(detail)
        if not qty:
            continue
        quote = market.get_quote(symbol, exchange)
        issue = _quote_issue(quote, symbol, exchange)
        price = None if issue else quote.last_price
        value = None if issue else qty * Decimal(str(price))
        if value is None:
            complete = False
        else:
            total += value
            unrealized += value - pos["cost"]
        out.append(
            {
                **detail,
                "quantity": float(qty),
                "avg_cost": round(float(pos["cost"] / qty), 2),
                "last_price": price,
                "market_value": None if issue else round(float(value), 2),
                "unrealized_pnl": None if issue else round(float(value - pos["cost"]), 2),
                "quote_status": issue or "available",
            }
        )
    return {
        "account_id": acct.id,
        "cash_balance": round(float(acct.cash_balance), 2),
        "positions": out,
        "equity": round(float(acct.cash_balance + total), 2) if complete else None,
        "starting_cash": round(float(acct.starting_cash), 2),
        "realized_pnl": round(float(realized), 2),
        "unrealized_pnl": round(float(unrealized), 2) if complete else None,
        "attribution": attribution,
        "valuation_complete": complete,
        "reconciliation": audit,
    }


def strategy_report(db: Session, user: User) -> dict:
    acct = get_or_create_account(db, user)
    orders = list(db.scalars(select(PaperOrder).where(PaperOrder.account_id == acct.id)))
    filled = [o for o in orders if o.status in {"filled", "partial"}]
    total_charges = sum(float(o.total_charges) for o in filled)
    buys = [o for o in filled if o.side == "buy"]
    sells = [o for o in filled if o.side == "sell"]
    valuation = positions(db, user)
    return {
        "orders_total": len(orders),
        "orders_filled": len(filled),
        "orders_rejected": sum(1 for o in orders if o.status == "rejected"),
        "buy_count": len(buys),
        "sell_count": len(sells),
        "total_charges_paid": round(total_charges, 2),
        **valuation,
    }
