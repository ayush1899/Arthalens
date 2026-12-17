"""Deterministic pseudo price-path generator for DEMO mode.

Reproducible: for a given (symbol, end date, count) the output is identical on
every machine and run. This powers demo charts/quotes without ever claiming the
numbers are real. Uses a seeded Mersenne Twister - no NumPy dependency so it
works even where scientific wheels are unavailable.
"""

from __future__ import annotations

import hashlib
import math
import random
from datetime import date, timedelta


def _seed_for(symbol: str) -> int:
    digest = hashlib.sha256(symbol.encode()).hexdigest()
    return int(digest[:8], 16)


def _weekdays_ending(end: date, count: int) -> list[date]:
    days: list[date] = []
    cursor = end
    while len(days) < count:
        if cursor.weekday() < 5:  # Mon-Fri (calendar module handles real holidays)
            days.append(cursor)
        cursor -= timedelta(days=1)
    return list(reversed(days))


def generate_bars(
    symbol: str,
    base_price: float,
    *,
    end: date,
    count: int = 260,
    annual_vol: float = 0.22,
    drift: float = 0.06,
) -> list[dict]:
    """Return a deterministic list of OHLCV dicts ending on ``end``."""
    rng = random.Random(_seed_for(symbol))
    daily_vol = annual_vol / math.sqrt(252)
    daily_drift = drift / 252

    dates = _weekdays_ending(end, count)
    price = base_price
    bars: list[dict] = []
    for d in dates:
        shock = rng.gauss(daily_drift, daily_vol)
        open_p = price
        close_p = max(1.0, open_p * math.exp(shock))
        intraday = abs(rng.gauss(0, daily_vol)) * open_p
        high_p = max(open_p, close_p) + intraday * 0.6
        low_p = max(1.0, min(open_p, close_p) - intraday * 0.6)
        volume = int(abs(rng.gauss(1.0, 0.3)) * 1_000_000 + 100_000)
        bars.append(
            {
                "bar_date": d,
                "open": round(open_p, 2),
                "high": round(high_p, 2),
                "low": round(low_p, 2),
                "close": round(close_p, 2),
                "adj_close": round(close_p, 2),
                "volume": volume,
            }
        )
        price = close_p
    return bars


def latest_quote_fields(symbol: str, base_price: float, *, end: date) -> dict:
    """Derive a deterministic snapshot quote from the generated series."""
    bars = generate_bars(symbol, base_price, end=end, count=260)
    last = bars[-1]
    prev = bars[-2] if len(bars) > 1 else bars[-1]
    closes = [b["close"] for b in bars]
    change = round(last["close"] - prev["close"], 2)
    change_pct = round((change / prev["close"]) * 100, 2) if prev["close"] else 0.0
    return {
        "last_price": last["close"],
        "change": change,
        "change_pct": change_pct,
        "open": last["open"],
        "high": last["high"],
        "low": last["low"],
        "prev_close": prev["close"],
        "volume": last["volume"],
        "week52_high": round(max(closes), 2),
        "week52_low": round(min(closes), 2),
    }
