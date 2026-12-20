"""Generate the once-daily, sourced cross-asset market outlook."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any

from app.core.config import settings
from app.core.indian import IST, now_ist, now_utc
from app.ml.market_context import fetch_public_market_context
from app.models.forecast import DailyMarketReportSnapshot
from app.providers.fixtures.data import EQUITIES, INDICES
from app.services import forecast_service, learning_service

METALS = [
    {"symbol": "GOLD", "name": "Gold futures proxy", "asset_class": "metal", "sector": "Precious metals"},
    {"symbol": "SILVER", "name": "Silver futures proxy", "asset_class": "metal", "sector": "Precious metals"},
]


def _next_session_date(today: date) -> date:
    """Skip weekends. Exchange holidays remain visible as a schedule caveat."""
    candidate = today + timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate


def _universe() -> list[dict[str, str]]:
    requested = settings.report_universe.strip().upper()
    if settings.data_mode.value != "DEMO":
        from app.services.catalog import list_universe
        from app.services.intelligence import nifty_members

        symbols = {s.strip().upper() for s in settings.report_symbols.split(",") if s.strip()}
        members = nifty_members() if requested == "NIFTY50" and not symbols else None
        return [
            {"symbol": row["symbol"], "name": row["name"], "asset_class": "equity", "sector": row["sector"]}
            for row in list_universe()
            if (not symbols or row["symbol"] in symbols)
            and (members is None or "NSE:" + row["isin"] in members)
        ]
    assets = [
        {
            "symbol": str(item["symbol"]),
            "name": str(item["name"]),
            "asset_class": "equity",
            "sector": str(item.get("sector", "")),
        }
        for item in EQUITIES
        if requested != "NIFTY50" or str(item.get("symbol", "")) in {
            "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "ITC", "LT", "SBIN",
            "BHARTIARTL", "AXISBANK", "KOTAKBANK", "HINDUNILVR", "BAJFINANCE", "MARUTI",
            "ASIANPAINT", "HCLTECH", "TATAMOTORS", "SUNPHARMA", "TATASTEEL", "NTPC",
            "POWERGRID", "ONGC", "WIPRO", "ULTRACEMCO", "TITAN", "ADANIENT", "ADANIPORTS",
            "NESTLEIND", "COALINDIA", "JSWSTEEL", "TECHM", "M&M", "GRASIM", "DRREDDY",
            "CIPLA", "BAJAJFINSV", "APOLLOHOSP", "DIVISLAB", "BPCL", "EICHERMOT", "BRITANNIA",
            "HEROMOTOCO", "INDUSINDBK", "TATACONSUM", "SBILIFE", "HDFCLIFE", "SHRIRAMFIN",
            "BEL", "TRENT", "ETERNAL", "JIOFIN",
        }
    ]
    assets.extend(
        {
            "symbol": str(item["code"]),
            "name": str(item["name"]),
            "asset_class": "index",
            "sector": "Market index",
        }
        for item in INDICES
    )
    assets.extend(METALS)
    return assets


def _forecast_asset(asset: dict[str, str]) -> dict[str, Any]:
    result = forecast_service.generate_forecast(asset["symbol"], "1d")
    opening = result.get("opening_outlook")
    provenance = result.get("provenance") or {}
    is_abstained = not opening or bool(opening.get("abstained", True))
    return {
        **asset,
        "signal": result.get("signal"),
        "abstained_before_learning": result.get("abstained", True),
        "probabilities": result.get("probabilities"),
        "probability_definition": result.get("probability_definition"),
        "model_confidence": result.get("model_confidence"),
        "confidence_score": result.get("confidence_score"),
        "expected_return": result.get("expected_return"),
        "prediction_interval_90pct": result.get("prediction_interval_90pct"),
        "expected_volatility": result.get("expected_volatility"),
        "downside_risk": result.get("downside_risk"),
        "scenarios": result.get("scenarios"),
        "explanation": result.get("explanation"),
        "disclaimer": result.get("disclaimer"),
        "expires_at": result.get("expires_at"),
        "out_of_sample_performance": result.get("out_of_sample_performance"),
        "price": result.get("latest_close"),
        "price_unit": "USD / troy oz" if asset["asset_class"] == "metal" else (
            "index points" if asset["asset_class"] == "index" else "INR"
        ),
        "latest_bar_date": result.get("latest_bar_date"),
        "opening_outlook": opening,
        "abstained": is_abstained,
        "abstain_reasons": (
            result.get("abstain_reasons", ["insufficient_opening_gap_oos_data"])
            if not opening
            else (opening.get("abstain_reasons", ["opening_gap_model_abstained"]) if is_abstained else [])
        ),
        "provenance": provenance,
        "market_regime": result.get("market_regime"),
        "model_ensemble": result.get("model_ensemble"),
    }


def generate_daily_report(db=None) -> dict[str, Any]:
    """Create a walk-forward-evaluated opening outlook for the supported universe."""
    assets = _universe()
    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="daily-forecast") as executor:
        items = list(executor.map(_forecast_asset, assets))
    if db is not None:
        learning_service.evaluate_expired_forecasts(db)
        for item in items:
            learning_service.apply_empirical_learning(db, item["symbol"], "1d", item)
            item["learning_status"] = learning_service.learning_status(db, symbol=item["symbol"], horizon="1d")
            learning_service.persist_prediction(db, item["symbol"], item)

    positive = sum(
        1 for item in items
        if not item["abstained"] and item["opening_outlook"]["direction"] == "positive"
    )
    negative = sum(
        1 for item in items
        if not item["abstained"] and item["opening_outlook"]["direction"] == "negative"
    )
    usable = sum(not item["abstained"] for item in items)
    now = now_utc()
    market_context = fetch_public_market_context()
    return {
        "report_date": now_ist().date().isoformat(),
        "forecast_for": _next_session_date(now_ist().date()).isoformat(),
        "generated_at": now.isoformat(),
        "data_mode": settings.data_mode.value,
        "market_context": market_context,
        "coverage": {
            "supported_assets": len(items),
            "covered_equities": sum(item["asset_class"] == "equity" for item in items),
            "covered_indices": sum(item["asset_class"] == "index" for item in items),
            "covered_metals": sum(item["asset_class"] == "metal" for item in items),
            "market_context_sources_available": sum(value is not None for value in market_context["values"].values()),
            "usable_opening_outlooks": usable,
            "abstained": len(items) - usable,
        "universe_note": (
                f"Configured {settings.report_universe} universe; {sum(item['asset_class'] == 'equity' for item in items)} equities, "
                "plus tracked indices and USD gold/silver futures proxies. Coverage depends on local instrument mapping."
            ),
        },
        "breadth": {"positive": positive, "negative": negative, "abstained_or_flat": len(items) - positive - negative},
        "items": items,
        "disclaimer": (
            "Research scenarios only, not personalized investment advice. Opening-gap probabilities are "
            "walk-forward tested and may abstain; confidence is not a guaranteed success rate. "
            "Gold and silver are USD futures proxies, not MCX or Indian retail prices."
        ),
    }


def get_or_create_daily_report(db, *, force: bool = False) -> dict[str, Any]:
    report_date: date = now_ist().date()
    data_mode = settings.data_mode.value
    existing = db.query(DailyMarketReportSnapshot).filter_by(
        report_date=report_date,
        data_mode=data_mode,
    ).one_or_none()
    if existing and ((not force and (existing.payload.get("report_date") == report_date.isoformat()
                                     or existing.generated_at.astimezone(IST).hour < 22
                                     or existing.generated_at == now_utc()))
                     or existing.generated_at.astimezone(IST).hour >= 22):
        return existing.payload

    payload = generate_daily_report(db)
    if existing:
        existing.generated_at = now_utc()
        existing.payload = payload
        db.commit()
        return payload
    snapshot = DailyMarketReportSnapshot(
        report_date=report_date,
        data_mode=data_mode,
        generated_at=now_utc(),
        payload=payload,
    )
    db.add(snapshot)
    db.commit()
    return payload
