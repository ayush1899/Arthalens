"""Read-only Upstox option chain summaries. Missing measurements remain null."""

import math
from datetime import date

import httpx

from app.core.indian import now_utc
from app.providers.open_sources import BrokerMarketDataProvider
from app.providers.registry import ProviderUnavailable, get_registry


def number(value):
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return value
    return None


def leg(option):
    market = option.get("market_data") or {}
    greeks = option.get("option_greeks") or {}
    oi, previous = number(market.get("oi")), number(market.get("prev_oi"))
    bid, ask = number(market.get("bid_price")), number(market.get("ask_price"))
    return {
        "oi": oi,
        "change": None if None in (oi, previous) else oi - previous,
        "volume": number(market.get("volume")),
        "iv": number(greeks.get("iv")) or None,
        "spread": ask - bid if bid and ask and ask >= bid else None,
    }


def summarize(rows, key, expiry):
    strikes = {}
    for entry in rows:
        strike = number(entry.get("strike_price"))
        if (
            not strike
            or strike in strikes
            or entry.get("expiry") != expiry.isoformat()
            or entry.get("underlying_key") != key
        ):
            raise ValueError("Mismatched or duplicate option contract")
        strikes[strike] = {
            "strike": strike,
            "call": leg(entry.get("call_options") or {}),
            "put": leg(entry.get("put_options") or {}),
        }
    if not strikes:
        raise ValueError("Empty option chain")
    totals = {}
    for side in ("call", "put"):
        oi = [row[side]["oi"] for row in strikes.values()]
        totals[side] = sum(oi) if None not in oi else None
    ratio = totals["put"] / totals["call"] if totals["call"] and totals["put"] is not None else None
    return {
        "provider": "Upstox",
        "expiry": expiry.isoformat(),
        "underlying": key,
        "retrieved": now_utc().isoformat(),
        "pcr": ratio,
        "strikes": [strikes[k] for k in sorted(strikes)],
    }


def fetch_chain(symbol: str, expiry: date):
    provider = get_registry().market
    if not isinstance(provider, BrokerMarketDataProvider):
        raise ProviderUnavailable("Connect an authorised Upstox account to view options.")
    key = provider.instrument_keys.get(symbol.upper())
    if not key:
        raise ProviderUnavailable("The underlying instrument is unmapped.")
    try:
        response = httpx.get(
            "https://api.upstox.com/v2/option/chain",
            params={"instrument_key": key, "expiry_date": expiry.isoformat()},
            headers=provider._headers(),
            timeout=12,
        )
        if response.status_code in (401, 403):
            raise ProviderUnavailable("Check Upstox authentication and permissions.")
        if response.status_code == 429:
            raise ProviderUnavailable("Upstox rate limit reached. Retry later.")
        response.raise_for_status()
        return summarize(response.json()["data"], key, expiry)
    except (httpx.HTTPError, KeyError, TypeError, AttributeError, ValueError):
        raise ProviderUnavailable("Option chain unavailable or invalid for this expiry.") from None
