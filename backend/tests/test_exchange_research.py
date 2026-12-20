import json
from datetime import date
from pathlib import Path

import httpx
import pytest
from app.core.config import DataMode, settings
from app.ml import exchange_research as research
from app.providers.fixtures.generator import generate_bars

START = date(2024, 7, 8)
END = date(2026, 10, 30)
NAMES = ["AAA", "BBB", "CCC"]


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_mode", DataMode.DELAYED)
    monkeypatch.setenv("BMA_DATA_ENTITLEMENTS", str(tmp_path / "grants.json"))

    def sample(exchange, name, start, end):
        return generate_bars(exchange + name, 100, end=end, count=500), "fixture"

    monkeypatch.setattr(research, "read_series", sample)
    monkeypatch.setattr(research, "resolve", lambda name, ex: ("1", "INE000000001"))
    return tmp_path


def grants(exchanges):
    items = [
        {
            "agreement_ref": "test-fixture-only",
            "provider": "tejhq-" + exchange,
            "symbols": NAMES,
            "history_start": str(START),
            "history_end": str(END),
            "expires": "2099-01-01",
            "model_training": True,
        }
        for exchange in exchanges
    ]
    Path("grants.json").write_text(json.dumps(items))


def test_missing_grant_stops_before_access(isolated, monkeypatch):
    grants(["NSE"])

    def fail(*args):
        pytest.fail("unexpected fetch")

    monkeypatch.setattr(research, "read_series", fail)
    with pytest.raises(PermissionError):
        research.run(NAMES, START, END, train=True)


def test_check_never_persists(isolated):
    result = research.run(NAMES, START, END)
    assert len(result["coverage"]) == 6
    assert not list(isolated.iterdir())


def test_both_exchanges_train_and_replay_on_fixtures(isolated):
    grants(["NSE", "BSE"])
    result = research.run(NAMES, START, END, train=True)
    assert result["production_eligible"] is False
    assert len(list(Path(result["output"]).glob("*.ubj"))) == 8
    for ex in ("NSE", "BSE"):
        assert result["evaluations"][ex]["sessions"] > 0
        single = result["evaluations"][ex + "-0"]
        assert single["training_last_target"] < single["test_first_target"]
        assert 0 <= single["brier"] <= 1


def test_cross_exchange_identity(isolated, monkeypatch):
    grants(["NSE", "BSE"])
    monkeypatch.setattr(research, "resolve", lambda name, ex: ("1", ex))
    with pytest.raises(ValueError, match="identifiers"):
        research.run(["AAA"], START, END, train=True)


def test_invalid_ohlcv_after_throttle(monkeypatch):
    req = httpx.Request("GET", "https://example.com")
    responses = iter(
        [
            httpx.Response(429, headers={"Retry-After": "1"}, request=req),
            httpx.Response(
                200,
                request=req,
                json={
                    "meta": {"symbol": "AAA", "exchange": "NSE", "count": 1, "from": str(START), "to": str(END)},
                    "data": [{"date": str(START), "open": 1, "high": 2, "low": 1, "close": 3, "volume": 5}],
                },
            ),
        ]
    )
    monkeypatch.setattr(research.httpx, "get", lambda *args, **kwargs: next(responses))
    monkeypatch.setattr(research.time, "sleep", lambda delay: None)
    with pytest.raises(ValueError, match="Invalid OHLCV"):
        research.read_series("NSE", "AAA", START, END)
