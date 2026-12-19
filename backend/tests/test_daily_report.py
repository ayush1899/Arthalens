from app.models.forecast import DailyMarketReportSnapshot
from app.services import daily_report_service


def test_daily_report_covers_supported_asset_classes_and_summarizes_forecasts(monkeypatch):
    assets = [
        {"symbol": "RELIANCE", "name": "Reliance Industries", "asset_class": "equity", "sector": "Energy"},
        {"symbol": "NIFTY50", "name": "NIFTY 50", "asset_class": "index", "sector": "Market index"},
        {"symbol": "GOLD", "name": "Gold futures proxy", "asset_class": "metal", "sector": "Precious metals"},
    ]
    monkeypatch.setattr(daily_report_service, "_universe", lambda: assets)

    def fake_forecast(symbol: str, horizon: str) -> dict:
        direction = "positive" if symbol == "RELIANCE" else "negative"
        abstained = symbol == "GOLD"
        return {
            "latest_close": 100.0,
            "latest_bar_date": "2025-01-02",
            "provenance": {"mode": "DELAYED", "provider_name": "test-provider"},
            "opening_outlook": {
                "direction": direction,
                "probabilities": {"positive": 0.6, "negative": 0.3, "flat": 0.1},
                "confidence_score": 6.0,
                "confidence_probability_pct": 60.0,
                "abstained": abstained,
                "out_of_sample_performance": {"directional_accuracy": 0.5},
                "label": "Next session opening gap vs previous close",
            },
            "abstained": abstained,
            "abstain_reasons": ["demo_data"] if abstained else [],
        }

    monkeypatch.setattr(daily_report_service.forecast_service, "generate_forecast", fake_forecast)
    report = daily_report_service.generate_daily_report()

    assert report["coverage"]["supported_assets"] == 3
    assert report["coverage"]["covered_equities"] == 1
    assert report["coverage"]["covered_indices"] == 1
    assert report["coverage"]["covered_metals"] == 1
    assert report["coverage"]["usable_opening_outlooks"] == 2
    assert report["breadth"] == {"positive": 1, "negative": 1, "abstained_or_flat": 1}
    assert report["items"][2]["price_unit"] == "USD / troy oz"
    assert "not personalized investment advice" in report["disclaimer"]


def test_daily_report_is_persisted_and_reused_for_the_same_date_and_mode(db, monkeypatch):
    payload = {"report_date": "2025-01-02", "items": [], "coverage": {"supported_assets": 0}}
    generated = 0

    def fake_generate() -> dict:
        nonlocal generated
        generated += 1
        return payload

    monkeypatch.setattr(daily_report_service, "generate_daily_report", fake_generate)
    assert daily_report_service.get_or_create_daily_report(db) == payload
    assert daily_report_service.get_or_create_daily_report(db) == payload
    assert generated == 1
    assert db.query(DailyMarketReportSnapshot).count() == 1
