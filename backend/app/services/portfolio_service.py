"""Portfolio analytics: positions, P&L, XIRR, allocation and risk.

Financial formulas are unit-tested with known examples. VaR is reported with
explicit limitations and is never presented as a maximum possible loss.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.portfolio import (
    TXN_BONUS,
    TXN_BUY,
    TXN_DIVIDEND,
    TXN_SELL,
    TXN_SPLIT,
    Portfolio,
    PortfolioTransaction,
)
from app.providers.registry import get_registry


@dataclass
class Lot:
    qty: float
    price: float
    trade_date: date


@dataclass
class Position:
    symbol: str
    exchange: str
    quantity: float = 0.0
    avg_cost: float = 0.0
    realized_pnl: float = 0.0
    invested: float = 0.0
    dividends: float = 0.0
    lots: list[Lot] = field(default_factory=list)


# ------------------------------------------------------------------ XIRR
def xnpv(rate: float, cashflows: list[tuple[date, float]]) -> float:
    if rate <= -1.0:
        return float("inf")
    t0 = cashflows[0][0]
    return sum(cf / (1.0 + rate) ** ((d - t0).days / 365.0) for d, cf in cashflows)


def xirr(cashflows: list[tuple[date, float]]) -> float | None:
    """Annualised IRR for dated cashflows via bisection (robust, no deps)."""
    if len(cashflows) < 2:
        return None
    cashflows = sorted(cashflows, key=lambda x: x[0])
    has_pos = any(cf > 0 for _, cf in cashflows)
    has_neg = any(cf < 0 for _, cf in cashflows)
    if not (has_pos and has_neg):
        return None
    low, high = -0.9999, 10.0
    f_low, f_high = xnpv(low, cashflows), xnpv(high, cashflows)
    if f_low * f_high > 0:
        return None
    for _ in range(200):
        mid = (low + high) / 2
        f_mid = xnpv(mid, cashflows)
        if abs(f_mid) < 1e-7:
            return round(mid, 6)
        if f_low * f_mid < 0:
            high, f_high = mid, f_mid
        else:
            low, f_low = mid, f_mid
    return round((low + high) / 2, 6)


# ------------------------------------------------------------------ positions
def build_positions(transactions: list[PortfolioTransaction]) -> dict[str, Position]:
    positions: dict[str, Position] = {}
    for t in sorted(transactions, key=lambda x: (x.trade_date, x.id or 0)):
        pos = positions.setdefault(t.symbol, Position(symbol=t.symbol, exchange=t.exchange))
        qty = float(t.quantity or 0)
        price = float(t.price or 0)
        if t.txn_type == TXN_BUY:
            pos.lots.append(Lot(qty=qty, price=price, trade_date=t.trade_date))
            pos.invested += qty * price + float(t.fees or 0)
            pos.quantity += qty
        elif t.txn_type == TXN_SELL:
            remaining = qty
            proceeds = qty * price - float(t.fees or 0)
            cost_basis = 0.0
            while remaining > 1e-9 and pos.lots:
                lot = pos.lots[0]
                take = min(lot.qty, remaining)
                cost_basis += take * lot.price
                lot.qty -= take
                remaining -= take
                if lot.qty <= 1e-9:
                    pos.lots.pop(0)
            pos.realized_pnl += proceeds - cost_basis
            pos.quantity -= qty
        elif t.txn_type == TXN_DIVIDEND:
            pos.dividends += qty * price if qty else price
        elif t.txn_type == TXN_SPLIT and t.ratio_from and t.ratio_to:
            factor = t.ratio_to / t.ratio_from
            for lot in pos.lots:
                lot.qty *= factor
                lot.price /= factor
            pos.quantity *= factor
        elif t.txn_type == TXN_BONUS and t.ratio_from and t.ratio_to:
            # ratio_to bonus shares for ratio_from held
            extra = pos.quantity * (t.ratio_to / t.ratio_from)
            if pos.lots:
                pos.lots.append(Lot(qty=extra, price=0.0, trade_date=t.trade_date))
            pos.quantity += extra
    for pos in positions.values():
        held_qty = sum(lot.qty for lot in pos.lots)
        held_cost = sum(lot.qty * lot.price for lot in pos.lots)
        pos.avg_cost = (held_cost / held_qty) if held_qty > 1e-9 else 0.0
    return positions


def analyze(db: Session, portfolio: Portfolio) -> dict:
    txns = list(db.scalars(select(PortfolioTransaction).where(PortfolioTransaction.portfolio_id == portfolio.id)))
    positions = build_positions(txns)
    registry = get_registry()

    holdings: list[dict[str, Any]] = []
    total_value = 0.0
    total_invested = 0.0
    total_realized = 0.0
    total_dividends = 0.0
    sector_map: dict[str, float] = {}
    from app.services.catalog import get_instrument_meta

    for sym, pos in positions.items():
        quote = registry.market.get_quote(sym, pos.exchange)
        ltp = quote.last_price if quote else pos.avg_cost
        held_qty = sum(lot.qty for lot in pos.lots)
        market_value = held_qty * ltp
        cost = held_qty * pos.avg_cost
        unrealized = market_value - cost
        total_value += market_value
        total_invested += cost
        total_realized += pos.realized_pnl
        total_dividends += pos.dividends
        meta = get_instrument_meta(sym)
        sector = meta["sector"] if meta else "Other"
        sector_map[sector] = sector_map.get(sector, 0.0) + market_value
        holdings.append(
            {
                "symbol": sym,
                "exchange": pos.exchange,
                "quantity": round(held_qty, 4),
                "avg_cost": round(pos.avg_cost, 2),
                "last_price": round(ltp, 2),
                "market_value": round(market_value, 2),
                "unrealized_pnl": round(unrealized, 2),
                "unrealized_pnl_pct": round((unrealized / cost * 100) if cost else 0.0, 2),
                "realized_pnl": round(pos.realized_pnl, 2),
                "dividends": round(pos.dividends, 2),
                "sector": sector,
                "provenance": quote.provenance.model_dump(mode="json") if quote else None,
            }
        )

    # allocation + concentration
    allocation = [
        {"symbol": h["symbol"], "weight_pct": round(h["market_value"] / total_value * 100, 2)}
        for h in holdings
        if total_value > 0
    ]
    sector_exposure = [
        {"sector": s, "value": round(v, 2), "weight_pct": round(v / total_value * 100, 2)}
        for s, v in sorted(sector_map.items(), key=lambda x: -x[1])
        if total_value > 0
    ]
    concentration = max((a["weight_pct"] for a in allocation), default=0.0)

    # cashflows for XIRR
    cashflows: list[tuple[date, float]] = []
    for t in txns:
        amt = float(t.quantity or 0) * float(t.price or 0)
        if t.txn_type == TXN_BUY:
            cashflows.append((t.trade_date, -(amt + float(t.fees or 0))))
        elif t.txn_type == TXN_SELL:
            cashflows.append((t.trade_date, amt - float(t.fees or 0)))
        elif t.txn_type == TXN_DIVIDEND:
            cashflows.append((t.trade_date, amt if amt else float(t.price or 0)))
    if total_value > 0:
        cashflows.append((date.today(), total_value))
    port_xirr = xirr(cashflows)

    risk = _portfolio_risk(holdings, portfolio.benchmark)

    return {
        "portfolio_id": portfolio.id,
        "name": portfolio.name,
        "benchmark": portfolio.benchmark,
        "summary": {
            "market_value": round(total_value, 2),
            "invested": round(total_invested, 2),
            "unrealized_pnl": round(total_value - total_invested, 2),
            "realized_pnl": round(total_realized, 2),
            "dividends": round(total_dividends, 2),
            "xirr_pct": round(port_xirr * 100, 2) if port_xirr is not None else None,
            "concentration_pct": round(concentration, 2),
        },
        "holdings": holdings,
        "allocation": allocation,
        "sector_exposure": sector_exposure,
        "risk": risk,
    }


def _portfolio_risk(holdings: list[dict[str, Any]], benchmark: str) -> dict:
    """Approximate portfolio risk from weighted demo histories."""
    if not holdings:
        return {}
    registry = get_registry()
    total_value = sum(h["market_value"] for h in holdings) or 1.0

    # build weighted daily returns
    series_returns: list[list[float]] = []
    weights: list[float] = []
    for h in holdings:
        sb = registry.historical.get_bars(h["symbol"], end=date.today())
        if not sb or len(sb.bars) < 30:
            continue
        closes = [b.close for b in sb.bars]
        rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
        series_returns.append(rets)
        weights.append(h["market_value"] / total_value)

    if not series_returns:
        return {"note": "Insufficient data for risk metrics."}

    n = min(len(r) for r in series_returns)
    series_returns = [r[-n:] for r in series_returns]
    port_rets = [sum(w * sr[i] for w, sr in zip(weights, series_returns, strict=False)) for i in range(n)]

    mean = statistics.mean(port_rets)
    vol = statistics.pstdev(port_rets)
    ann_vol = vol * math.sqrt(252)
    downside = [r for r in port_rets if r < 0]
    downside_dev = statistics.pstdev(downside) * math.sqrt(252) if len(downside) > 1 else 0.0
    rf_daily = 0.065 / 252
    sharpe = ((mean - rf_daily) / vol * math.sqrt(252)) if vol else 0.0
    sortino = ((mean - rf_daily) / (downside_dev / math.sqrt(252))) if downside_dev else 0.0

    # benchmark beta
    bench = registry.historical.get_bars(
        {"NIFTY50": "NIFTY50", "SENSEX": "SENSEX"}.get(benchmark, "NIFTY50"), end=date.today()
    )
    beta = None
    if bench and len(bench.bars) > n:
        bcloses = [b.close for b in bench.bars][-(n + 1) :]
        brets = [math.log(bcloses[i] / bcloses[i - 1]) for i in range(1, len(bcloses))]
        if len(brets) == n and statistics.pvariance(brets) > 0:
            cov = sum((port_rets[i] - mean) * (brets[i] - statistics.mean(brets)) for i in range(n)) / n
            beta = round(cov / statistics.pvariance(brets), 3)

    # historical VaR (1-day, 95%)
    sorted_rets = sorted(port_rets)
    var_95 = sorted_rets[max(0, int(0.05 * len(sorted_rets)))]

    return {
        "annualized_volatility_pct": round(ann_vol * 100, 2),
        "sharpe_ratio": round(sharpe, 3),
        "sortino_ratio": round(sortino, 3),
        "beta": beta,
        "value_at_risk_1d_95_pct": round(abs(var_95) * 100, 2),
        "limitations": (
            "VaR is a 1-day 95% historical estimate from demo price history. It is "
            "NOT a worst-case loss, assumes the past resembles the future, ignores "
            "tail risk beyond the 95th percentile and liquidity gaps. Treat as "
            "indicative only."
        ),
    }
