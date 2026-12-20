"""Ephemeral informational queries only. No staging or model training."""

import json
import math
import re
from datetime import date, datetime, timedelta

import httpx

from app.core.indian import now_ist

NSE = "https://mcp.nseindia.in/bhavcopy/cm/mcp"


def call(name, **args):
    response = httpx.post(
        NSE,
        headers={"Accept": "application/json, text/event-stream"},
        timeout=18,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}},
    )
    response.raise_for_status()
    result = response.json()["result"]
    if result.get("isError"):
        raise ValueError("NSE request failed")
    data = json.loads(result["content"][0]["text"])
    if data.get("error"):
        raise ValueError("Unavailable period")
    return data


def history(symbol, end, index=False):
    symbol = symbol.upper().strip()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9&. _-]{0,63}", symbol) or end > now_ist().date():
        raise ValueError("Invalid history request")
    actions = []
    warning = None
    if index:
        page = call("get_index_history", indexName=symbol, months=12, endDate=end.isoformat())
        field = "indexName"
    else:
        try:
            events = call(
                "get_corporate_actions",
                symbol=symbol,
                fromDate=(end - timedelta(days=100)).isoformat(),
                toDate=end.isoformat(),
            )
            if events["symbol"] != symbol or events.get("warning"):
                raise ValueError("Partial actions")
            actions = events["actions"]
        except (ValueError, KeyError, httpx.HTTPError):
            warning = "Corporate action lookup incomplete. Prices are unadjusted."
        page = call("get_stock_history", symbol=symbol, months=3, endDate=end.isoformat())
        field = "symbol"
    rows = {}
    for row in page["data"]:
        day = date.fromisoformat(row["date"])
        if row[field].upper() != symbol or day > end or day in rows or (not index and row["series"] != "EQ"):
            raise ValueError("Unexpected record")
        bar = {key: row.get(key) for key in ("open", "high", "low", "close", "volume")}
        if any(v is not None and (not math.isfinite(v) or v < 0) for v in bar.values()) or not bar["close"]:
            raise ValueError("Invalid bar")
        if not index and not (
            0 < bar["low"] <= min(bar["open"], bar["close"]) <= max(bar["open"], bar["close"]) <= bar["high"]
            and bar["volume"] is not None
        ):
            raise ValueError("Invalid equity record")
        rows[day] = dict(date=day.isoformat(), **bar)
    if not rows or len(rows) != page["trading_days"]:
        raise ValueError("Missing series")
    cursor = page.get("next_end_date")
    if cursor and date.fromisoformat(cursor) >= min(rows):
        raise ValueError("Invalid cursor")
    return {
        "source": "NSE Bhavcopy MCP",
        "symbol": symbol,
        "rows": [rows[d] for d in sorted(rows)],
        "next_end_date": cursor,
        "warning": warning,
        "actions": [
            {"date": a["exDate"], "type": a["actionType"], "purpose": a["purpose"]}
            for a in actions
            if min(rows) <= date.fromisoformat(a["exDate"]) <= max(rows)
        ],
    }


def nav(code, end):
    if not re.fullmatch("[0-9]{5,8}", code):
        raise ValueError("Expected mutual fund scheme code")
    response = httpx.get(f"https://api.mfapi.in/mf/{code}", timeout=18)
    response.raise_for_status()
    payload = response.json()
    if str(payload["meta"]["scheme_code"]) != code:
        raise ValueError("Scheme mismatch")
    rows = {}
    for item in payload["data"]:
        day = datetime.strptime(item["date"], "%d-%m-%Y").date()
        value = float(item["nav"])
        if day <= end:
            if day in rows or value <= 0 or not math.isfinite(value):
                raise ValueError("Invalid NAV")
            rows[day] = {"date": day.isoformat(), "close": value}
    if not rows:
        raise ValueError("No NAV records")
    return {
        "source": "MFapi NAV",
        "symbol": payload["meta"]["scheme_name"],
        "rows": [rows[d] for d in sorted(rows)],
        "actions": [],
        "warning": "Fund NAV in INR. This is a mutual fund series, separate from equity prices.",
    }
