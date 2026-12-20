"""Deterministic market regime and contextual feature helpers."""

from __future__ import annotations

import math
import time
from datetime import UTC, datetime
from functools import lru_cache

import httpx

from app.core.indian import now_utc


def classify_regime(closes: list[float], india_vix: float | None = None) -> dict:
    if len(closes) < 30:
        return {"regime": "insufficient_history", "confidence": 0.0}
    returns = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes)) if closes[i - 1] > 0]
    recent = returns[-20:]
    volatility = math.sqrt(sum(value * value for value in recent) / max(1, len(recent))) * math.sqrt(252)
    trend = closes[-1] / closes[-min(21, len(closes))] - 1
    vix = india_vix if india_vix is not None else volatility * 100
    if vix >= 25 or volatility >= 0.32:
        regime = "high_volatility"
    elif trend > 0.04:
        regime = "bull_trend"
    elif trend < -0.04:
        regime = "bear_trend"
    else:
        regime = "range_bound"
    return {
        "regime": regime,
        "annualized_realized_volatility": volatility,
        "india_vix": india_vix,
        "trend_20d": trend,
        "confidence": min(1.0, abs(trend) * 5 + volatility),
    }


def add_context_features(
    features: list[float],
    *,
    index_return: float | None = None,
    vix: float | None = None,
    fii_net: float | None = None,
    dii_net: float | None = None,
    put_call_ratio: float | None = None,
) -> list[float]:
    """Append as-of market context. Missing data uses neutral values and a missingness flag."""
    values = [index_return, vix, fii_net, dii_net, put_call_ratio]
    encoded = [float(value) if value is not None and math.isfinite(float(value)) else 0.0 for value in values]
    flags = [1.0 if value is None else 0.0 for value in values]
    return [*features, *encoded, *flags]


def fetch_public_market_context() -> dict:
    from app.core.config import settings
    from app.services.intelligence import snapshot

    if settings.data_mode.value == "DEMO":
        return {"values": {}, "sources": {}}
    data = snapshot("")
    global_context = _global_context(int(time.time() // 900)) if settings.open_market_enabled else {}
    return {"values": {}, "sources": {}, **global_context,
            "institutional": data["institutional"], "macro": data["macro"]}


@lru_cache(maxsize=1)
def _global_context(bucket: int) -> dict:
    """Cache delayed observations for a single quarter-hour bucket."""
    context: dict = {"retrieved_at": now_utc().isoformat(), "sources": {}, "values": {}}
    yahoo_symbols = {
        "sp500": "%5EGSPC",
        "nasdaq": "%5EIXIC",
        "vix": "%5EVIX",
        "dollar_index": "DX-Y.NYB",
        "brent": "BZ%3DF",
        "usdinr": "INR%3DX",
    }
    for name, ticker in yahoo_symbols.items():
        try:
            response = httpx.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
                params={"range": "5d", "interval": "1d"},
                timeout=8,
                headers={"User-Agent": "ArthaLens local research"},
            )
            response.raise_for_status()
            chart = response.json()["chart"]["result"][0]
            meta = chart["meta"]
            context["values"][name] = {
                "value": meta.get("regularMarketPrice"),
                "previous_close": meta.get("chartPreviousClose"),
                "market_timestamp": datetime.fromtimestamp(meta.get("regularMarketTime", 0), UTC).isoformat()
                if meta.get("regularMarketTime")
                else None,
            }
            context["sources"][name] = {
                "provider": "Yahoo Finance chart",
                "licence": "unknown",
                "classification": "delayed/unspecified",
            }
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            context["values"][name] = None
            context["sources"][name] = {"status": "unavailable"}
    return context
