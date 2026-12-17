"""Gold and precious-metals dashboard."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query

from app.core.disclaimers import DEMO_MODE
from app.providers.dto import GoldPriceDTO
from app.providers.registry import get_registry

router = APIRouter()


@router.get("/prices", response_model=list[GoldPriceDTO])
def prices() -> list[GoldPriceDTO]:
    return get_registry().gold.get_prices()


@router.get("/overview")
def overview() -> dict:
    prices = get_registry().gold.get_prices()
    return {
        "prices": [p.model_dump(mode="json") for p in prices],
        "price_kinds_explained": {
            "benchmark": "Reference/benchmark bullion price before taxes and making charges.",
            "futures": "Exchange futures price (requires licensed MCX/commodity data).",
            "indicative_retail": "Indicative retail price (only when a reliable provider exists).",
            "jeweller": "Jeweller quote including making charges (provider-specific).",
        },
        "tax_context": (
            "Retail gold typically attracts 3% GST plus making charges; benchmark "
            "prices shown here exclude these. City-level retail prices are never "
            "invented and appear only when a real provider supplies them."
        ),
        "note": DEMO_MODE,
    }


@router.get("/history")
def history(
    metal: str = Query(default="gold", pattern="^(gold|silver)$"),
    purity: str = Query(default="24K"),
) -> dict:
    """Deterministic demo history for the chosen metal."""
    from app.providers.fixtures.generator import generate_bars

    base = {"gold": 7400.0, "silver": 90.0}[metal]
    bars = generate_bars(f"{metal.upper()}{purity}", base, end=date.today(), count=180)
    return {
        "metal": metal,
        "purity": purity,
        "series": [{"date": b["bar_date"].isoformat(), "price_per_gram": b["close"]} for b in bars],
        "mode": "DEMO",
        "note": DEMO_MODE,
    }
