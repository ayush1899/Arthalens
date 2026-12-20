"""Demo fundamentals with explicit per-metric basis labels.

In DEMO mode fundamentals are derived deterministically and every value is
labelled ``estimated``/``calculated``/``unavailable`` - never ``reported`` -
so no fabricated figure is ever presented as an official reported number.
"""

from __future__ import annotations

import math
import statistics
from datetime import date

from app.providers.fixtures.generator import _seed_for, generate_bars


def _metric(value: float | None, basis: str, unit: str = "") -> dict:
    if value is None:
        return {"value": None, "basis": "unavailable", "unit": unit}
    return {"value": round(value, 4), "basis": basis, "unit": unit}


def compute_demo_fundamentals(symbol: str, base_price: float, last_price: float) -> dict:
    """Deterministic demo fundamentals keyed off the symbol seed."""
    seed = _seed_for(symbol)
    # deterministic pseudo values in sensible ranges
    eps = round(base_price / (12 + seed % 18), 2)  # implies PE ~12..30
    book_value = round(base_price / (2 + (seed % 5)), 2)
    shares_cr = round(50 + (seed % 900), 2)  # shares in crore (demo)
    dividend_per_share = round(eps * ((seed % 40) / 100), 2)

    pe = last_price / eps if eps else None
    pb = last_price / book_value if book_value else None
    div_yield = (dividend_per_share / last_price * 100) if last_price else None
    market_cap = last_price * shares_cr * 1e7  # crore shares -> absolute

    return {
        "market_cap": _metric(market_cap, "calculated", "INR"),
        "pe_ratio": _metric(pe, "calculated", "x"),
        "pb_ratio": _metric(pb, "calculated", "x"),
        "eps": _metric(eps, "estimated", "INR"),
        "book_value": _metric(book_value, "estimated", "INR"),
        "dividend_yield": _metric(div_yield, "calculated", "%"),
        "dividend_per_share": _metric(dividend_per_share, "estimated", "INR"),
        "shares_outstanding": _metric(shares_cr * 1e7, "estimated", "shares"),
        "roe": _metric(None, "unavailable", "%"),  # not derivable in demo
        "debt_to_equity": _metric(None, "unavailable", "x"),
    }


def compute_risk_metrics(symbol: str, base_price: float, *, end: date) -> dict:
    bars = generate_bars(symbol, base_price, end=end, count=252)
    return risk_from_closes([b["close"] for b in bars])


def risk_from_closes(closes):
    if any(not math.isfinite(x) or x<=0 for x in closes):
        return {}
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    if len(rets) < 2:
        return {}
    daily_vol = statistics.pstdev(rets)
    ann_vol = daily_vol * math.sqrt(252)
    # max drawdown
    peak = closes[0]
    max_dd = 0.0
    for c in closes:
        peak = max(peak, c)
        max_dd = min(max_dd, (c - peak) / peak)
    return {
        "annualized_volatility": {"value": round(ann_vol, 4), "basis": "calculated", "unit": ""},
        "max_drawdown": {"value": round(max_dd, 4), "basis": "calculated", "unit": ""},
        "mean_daily_return": {"value": round(statistics.mean(rets), 6), "basis": "calculated"},
        "observations": len(rets),
    }
