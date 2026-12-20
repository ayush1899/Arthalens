import json
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest
from app.core.config import DataMode, settings
from app.models.market import Exchange, Instrument
from app.providers.entitlements import agreement
from app.providers.ledger import LedgerMacro
from app.services import intelligence, learning_service, macro_feed


def test_maturity_counts_completed_sessions():
    start = date(2025, 1, 2)
    created = datetime(2025, 1, 2, 12, tzinfo=UTC)
    bars = [SimpleNamespace(bar_date=date(2025, 1, n)) for n in (2, 3, 6, 7, 8, 9)]
    select = learning_service.matured_session
    assert select(bars, start, created, 5, datetime(2025, 1, 9, 9, tzinfo=UTC)) is None
    assert select(bars[:-1], start, created, 5, datetime(2025, 1, 10, tzinfo=UTC)) is None
    assert select(bars, start, created, 5, datetime(2025, 1, 9, 11, tzinfo=UTC)) == bars[-1]


def test_session_dedup_and_mode_filter(db, monkeypatch):
    exchange = Exchange(code="UNIT", name="unit")
    db.add(exchange)
    db.flush()
    db.add(Instrument(exchange_id=exchange.id, symbol="UNIT", name="unit", instrument_type="EQUITY"))
    db.flush()
    result = {
        "latest_bar_date": "2025-01-02",
        "latest_close": 123,
        "horizon": "1d",
        "probabilities": {"down": 0.2, "neutral": 0.3, "up": 0.5},
        "provenance": {"mode": "DEMO", "licence": "fixture"},
    }
    first = learning_service.persist_prediction(db, "UNIT", result)
    second = learning_service.persist_prediction(db, "UNIT", result)
    assert first.id == second.id
    assert learning_service.learning_status(db, "UNIT")["total_predictions"] == 1
    assert not learning_service.learning_status(db, "UNKNOWN")["total_predictions"]
    monkeypatch.setattr(settings, "data_mode", DataMode.DELAYED)
    assert not learning_service.learning_status(db, "UNIT")["total_predictions"]


def test_licence_scope(tmp_path, monkeypatch):
    path = tmp_path / "rights.json"
    monkeypatch.setenv("BMA_DATA_ENTITLEMENTS", str(path))
    day = date(2025, 1, 1)
    grant = {
        "agreement_ref": "test-only",
        "provider": "upstox-market-data",
        "symbols": ["ABC"],
        "history_start": "2024-01-01",
        "history_end": "2025-12-31",
        "expires": "2099-12-31",
        "model_training": True,
    }
    assert agreement(grant["provider"], "ABC", day, day) is None
    path.write_text(json.dumps([grant]))
    assert agreement(grant["provider"], "ABC", day, day) == "test-only"
    assert agreement(grant["provider"], "OTHER", day, day) is None
    assert agreement("fixture", "ABC", day, day) is None
    path.write_text(json.dumps([{**grant, "expires": "2025-12-31"}]))
    assert agreement(grant["provider"], "ABC", day, day) is None


def test_published_macro_adapter(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_mode", DataMode.DELAYED)
    path = tmp_path / "file.csv"
    contents = "source,metric,value,unit,effective,published\nhttps://www.rbi.org.in/,example,2,%,2024-03-01,2024-03-02T01:00:00Z\n"
    path.write_text(contents)
    intelligence.ingest(macro_feed.domestic(path, "RBI"))
    assert LedgerMacro().get_indicators()[0].value == 2
    path.write_text(contents.replace("rbi.org.in", "rbi.org.in.example.com"))
    with pytest.raises(ValueError):
        macro_feed.domestic(path, "RBI")


def test_fred_missing_values_and_date(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "test")
    body = {"count": 2, "observations": [{"date": "2024-01-01", "value": "."}, {"date": "2024-01-02", "value": "3"}]}
    monkeypatch.setattr(
        macro_feed.httpx.Client,
        "get",
        lambda *a, **k: SimpleNamespace(raise_for_status=lambda: None, json=lambda: body),
    )
    rows = macro_feed.fred("EXAMPLE", "%", date(2024, 1, 1))
    assert len(rows) == 1 and rows[0].value == 3
    assert rows[0].published.date() > rows[0].effective


def test_split_revisions_are_forward_only():
    from app.services.point_in_time import adjusted

    bars = [
        {"bar_date": date(2024, 1, d), "open": 10, "high": 10, "low": 10, "close": 10, "volume": 90} for d in (1, 2, 3)
    ]
    first = {
        "metric": "split",
        "published": datetime(2024, 1, 1, tzinfo=UTC),
        "effective": datetime(2024, 1, 2, tzinfo=UTC),
        "value": 2,
    }
    later = dict(first, published=datetime(2024, 1, 2, 20, tzinfo=UTC), value=3)
    result = adjusted(bars, [later, first])
    assert [b["close"] for b in result] == [10, 20, 30]
    assert [b["volume"] for b in result] == [90, 45, 30]
    assert bars[-1]["close"] == 10
