from app.models.forecast import DailyMarketReportSnapshot, Forecast, ForecastOutcome
from app.models.market import Exchange, Instrument
from app.services import daily_report_service, learning_service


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
    assert report["coverage"]["market_context_sources_available"] == 0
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

    def fake_generate(db=None) -> dict:
        nonlocal generated
        generated += 1
        return payload

    monkeypatch.setattr(daily_report_service, "generate_daily_report", fake_generate)
    assert daily_report_service.get_or_create_daily_report(db) == payload
    assert daily_report_service.get_or_create_daily_report(db) == payload
    assert generated == 1
    assert db.query(DailyMarketReportSnapshot).count() == 1


def test_learning_status_is_transparent_and_warming_up_without_outcomes(db):
    status = learning_service.learning_status(db)
    assert status["learning_status"] == "warming_up"
    assert status["accuracy"] is None
    assert status["scored_predictions"] == 0


def test_empirical_learning_blend_requires_20_scored_outcomes(db):
    exchange = Exchange(code="NSE-TEST", name="Test Exchange")
    db.add(exchange)
    db.flush()
    instrument = Instrument(
        exchange_id=exchange.id,
        symbol="LEARNTEST",
        name="Learning Test",
        instrument_type="EQUITY",
    )
    db.add(instrument)
    db.flush()

    forecasts = []
    for _index in range(20):
        forecast = Forecast(
            instrument_id=instrument.id,
            horizon="1d",
            signal="bullish_research_signal",
            prob_up=0.7,
            prob_down=0.2,
            prob_neutral=0.1,
            model_confidence=0.7,
            abstained=False,
            explanation={"learning": {"base_close": 100.0}},
            created_at=learning_service.now_utc(),
            expires_at=learning_service.now_utc(),
            provenance={},
        )
        db.add(forecast)
        db.flush()
        forecasts.append(forecast)
        db.add(
            ForecastOutcome(
                forecast_id=forecast.id,
                realized_return=0.01,
                realized_direction="up",
                correct=True,
                evaluated_at=learning_service.now_utc(),
            )
        )
    db.commit()

    status = learning_service.learning_status(db, symbol="LEARNTEST", horizon="1d")
    assert status["learning_status"] == "learning"
    assert status["scored_predictions"] == 20
    assert status["accuracy_percent"] == 100.0

    result = {
        "symbol": "LEARNTEST",
        "horizon": "1d",
        "abstained": False,
        "signal": "bullish_research_signal",
        "probabilities": {"down": 0.2, "up": 0.7, "neutral": 0.1},
        "model_confidence": 0.7,
    }
    learned = learning_service.apply_empirical_learning(db, "LEARNTEST", "1d", result)
    assert learned["learning"]["blend_applied"] is True
    assert learned["learning"]["empirical_prior"]["up"] == 1.0
    assert learned["probabilities"]["up"] > 0.7


def test_non_demo_report_requires_verified_membership(tmp_path, monkeypatch):
    from app.core.config import DataMode, settings
    from app.providers.open_sources import BrokerMarketDataProvider

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_mode", DataMode.DELAYED)
    monkeypatch.setattr(settings, "report_universe", "NIFTY50")
    monkeypatch.setattr(settings, "report_symbols", "")
    monkeypatch.setattr(BrokerMarketDataProvider, "_load_instruments", lambda: {"ABC": "NSE_EQ|INE000000001"})
    assert daily_report_service._universe() == []
    monkeypatch.setattr(settings, "report_symbols", "ABC")
    assert daily_report_service._universe()[0]["symbol"] == "ABC"
