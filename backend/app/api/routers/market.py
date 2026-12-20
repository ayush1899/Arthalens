"""Market dashboard endpoints (served from the active provider)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.providers.dto import BreadthDTO, IndexDTO, MarketStatusDTO, QuoteDTO
from app.providers.registry import get_registry

router = APIRouter()


@router.get("/indices", response_model=list[IndexDTO])
def indices(codes: str | None = Query(default=None)) -> list[IndexDTO]:
    registry = get_registry()
    code_list = [c.strip().upper() for c in codes.split(",")] if codes else None
    return registry.market.get_indices(code_list)


@router.get("/status", response_model=MarketStatusDTO)
def status(exchange: str = "NSE") -> MarketStatusDTO:
    return get_registry().market.get_market_status(exchange)


@router.get("/breadth", response_model=BreadthDTO)
def breadth(universe: str = "NIFTY50") -> BreadthDTO:
    return get_registry().market.get_breadth(universe)


@router.get("/movers")
def movers(limit: int = Query(default=5, ge=1, le=20)) -> dict:
    registry = get_registry()
    gainers, losers = registry.market.get_gainers_losers(limit=limit)
    active = registry.market.get_most_active(limit=limit)
    return {
        "gainers": [q.model_dump(mode="json") for q in gainers],
        "losers": [q.model_dump(mode="json") for q in losers],
        "most_active": [q.model_dump(mode="json") for q in active],
    }


@router.get("/heatmap")
def heatmap() -> dict:
    registry = get_registry()
    from app.providers.fixtures import data as fx

    quotes = registry.market.get_quotes([e["symbol"] for e in fx.EQUITIES])
    by_sector: dict[str, list[QuoteDTO]] = {}
    sym_sector = {e["symbol"]: e["sector"] for e in fx.EQUITIES}
    for q in quotes:
        by_sector.setdefault(sym_sector.get(q.symbol, "Other"), []).append(q)

    cells = []
    sectors = []
    for sector, qs in sorted(by_sector.items()):
        avg = round(sum(q.change_pct for q in qs) / len(qs), 2) if qs else 0.0
        sectors.append({"sector": sector, "avg_change_pct": avg, "count": len(qs)})
        for q in qs:
            cells.append(
                {
                    "sector": sector,
                    "symbol": q.symbol,
                    "name": q.name,
                    "change_pct": q.change_pct,
                    "last_price": q.last_price,
                }
            )
    provenance = quotes[0].provenance.model_dump(mode="json") if quotes else None
    return {"sectors": sectors, "cells": cells, "provenance": provenance}


@router.get("/quote/{symbol}", response_model=QuoteDTO)
def quote(symbol: str, exchange: str = "NSE") -> QuoteDTO:
    from app.core.errors import NotFoundError

    q = get_registry().market.get_quote(symbol, exchange)
    if not q:
        raise NotFoundError(f"No quote for {symbol}.")
    return q


@router.get("/macro")
def macro() -> dict:
    """Available macroeconomic indicators with per-source provenance."""
    indicators = get_registry().macro.get_indicators()
    return {
        "indicators": [m.model_dump(mode="json") for m in indicators],
        "note": "Values are demo fixtures, not official RBI/MoSPI figures."
        if get_registry().macro.mode.value == "DEMO"
        else "Published data. Review each observation's source and effective date.",
    }
