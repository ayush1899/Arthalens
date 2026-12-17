"""Stock search, detail, fundamentals, history, filings and corporate actions."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query

from app.core.errors import NotFoundError
from app.providers.dto import BarSeriesDTO, CorporateActionDTO, FilingDTO
from app.providers.registry import get_registry
from app.services import catalog
from app.services.fundamentals import compute_demo_fundamentals, compute_risk_metrics

router = APIRouter()


@router.get("/search")
def search(q: str = Query(default=""), limit: int = Query(default=20, ge=1, le=50)) -> dict:
    return {"query": q, "results": catalog.search(q, limit)}


@router.get("/{symbol}")
def detail(symbol: str, exchange: str = "NSE") -> dict:
    registry = get_registry()
    meta = catalog.get_instrument_meta(symbol)
    quote = registry.market.get_quote(symbol, exchange)
    if not meta or not quote:
        raise NotFoundError(f"Unknown symbol {symbol}.")

    from app.providers.fixtures.data import EQUITIES

    base = next((e["base"] for e in EQUITIES if e["symbol"] == symbol.upper()), quote.last_price)
    fundamentals = compute_demo_fundamentals(symbol.upper(), base, quote.last_price)
    risk = compute_risk_metrics(symbol.upper(), base, end=quote.market_ts.date())
    peers = [r for r in catalog.list_universe() if r["sector"] == meta["sector"] and r["symbol"] != symbol.upper()][:6]

    return {
        "symbol": symbol.upper(),
        "exchange": exchange,
        "name": meta["name"],
        "sector": meta["sector"],
        "industry": meta["industry"],
        "quote": quote.model_dump(mode="json"),
        "fundamentals": fundamentals,
        "risk_metrics": risk,
        "peers": peers,
        "provenance": quote.provenance.model_dump(mode="json"),
        "metric_basis_legend": {
            "reported": "As reported in official filings",
            "calculated": "Derived from other values",
            "estimated": "Model/demo estimate",
            "adjusted": "Adjusted for corporate actions",
            "unavailable": "Not available for this instrument",
        },
    }


@router.get("/{symbol}/history", response_model=BarSeriesDTO)
def history(
    symbol: str,
    exchange: str = "NSE",
    interval: str = Query(default="1d"),
    start: date | None = None,
    end: date | None = None,
) -> BarSeriesDTO:
    series = get_registry().historical.get_bars(symbol, exchange=exchange, interval=interval, start=start, end=end)
    if not series:
        raise NotFoundError(f"No history for {symbol}.")
    return series


@router.get("/{symbol}/filings", response_model=list[FilingDTO])
def filings(symbol: str, exchange: str = "NSE") -> list[FilingDTO]:
    return get_registry().filings.get_filings(symbol, exchange)


@router.get("/{symbol}/corporate-actions", response_model=list[CorporateActionDTO])
def corporate_actions(symbol: str, exchange: str = "NSE") -> list[CorporateActionDTO]:
    return get_registry().filings.get_corporate_actions(symbol, exchange)
