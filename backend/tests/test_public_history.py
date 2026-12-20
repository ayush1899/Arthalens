from datetime import date, datetime
from types import SimpleNamespace

import pytest
from app.core.config import DataMode, settings
from app.core.indian import IST
from app.providers import dhan_history as dhan
from app.services import public_history as public
from app.services.market_data_pipeline import stage_daily


def test_private_reference(client, auth_headers, monkeypatch):
    url = "/api/intelligence/reference?kind=equity&symbol=TCS&end=2025-01-02"
    assert client.get(url).status_code == 401
    row = {
        "symbol": "TCS",
        "series": "EQ",
        "date": "2025-01-02",
        "open": 20,
        "high": 22,
        "low": 19,
        "close": 21,
        "volume": 100,
    }

    def fake(name, **args):
        if name == "get_corporate_actions":
            return {"symbol": "TCS", "actions": [{"exDate": row["date"], "actionType": "BONUS", "purpose": "test"}]}
        return {"data": [row], "trading_days": 1, "next_end_date": "2025-01-01"}

    monkeypatch.setattr(public, "call", fake)
    headers = auth_headers()
    r = client.get(url, headers=headers)
    assert r.json()["actions"][0]["type"] == "BONUS"
    assert "no-store" in r.headers["cache-control"]
    row["symbol"] = "OTHER"
    assert client.get(url, headers=headers).status_code == 502


def test_dhan_staging(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_mode", DataMode.DELAYED)
    monkeypatch.delenv("DHAN_ACCESS_TOKEN", raising=False)
    day = date(2024, 1, 2)
    provider = dhan.DhanDaily("NSE", day)
    with pytest.raises(ValueError, match="DHAN_ACCESS_TOKEN"):
        provider.get_bars("ABC", end=day)
    monkeypatch.setenv("DHAN_ACCESS_TOKEN", "test")
    monkeypatch.setattr(dhan, "resolve", lambda *args: ("123", "INE000000001"))

    def fake(url, headers, json, **kwargs):
        data = {"open": [], "high": [], "low": [], "close": [], "volume": [], "timestamp": []}
        if json["fromDate"] == "2024-01-02":
            data = {
                "open": [10],
                "high": [11],
                "low": [9],
                "close": [10],
                "volume": [5],
                "timestamp": [datetime(2024, 1, 2, tzinfo=IST).timestamp()],
            }
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: data)

    monkeypatch.setattr(dhan.httpx, "post", fake)
    assert stage_daily(provider, ["ABC"])["inserted"] == 1
    assert stage_daily(provider, ["ABC"])["inserted"] == 0
    assert provider.get_bars("ABC", end=day).provenance.licence.value == "unknown"


def test_other_scripts_abstain(monkeypatch):
    from app.services.filing_evidence import sentiment

    monkeypatch.delenv("BMA_INDIC_SENTIMENT_PATH", raising=False)
    assert sentiment("வங்கியின் லாபம்")["status"] == "unavailable"


def test_hindi_api(client, auth_headers, monkeypatch):
    import os

    from app.services import filing_evidence as evidence

    if not os.getenv("TEST_FLAME2"):
        monkeypatch.setenv("BMA_INDIC_SENTIMENT_PATH", ".")
        monkeypatch.setattr(
            evidence,
            "classifier",
            lambda path: (
                lambda *args, **kw: [
                    {"label": k, "score": v}
                    for k, v in zip(["positive", "negative", "neutral"], [0.8, 0.1, 0.1], strict=True)
                ]
            ),
        )
    result = client.post(
        "/api/research-docs/sentiment", headers=auth_headers(), json={"text": "कंपनी का मुनाफा दोगुना हुआ और बिक्री बढ़ी"}
    )
    assert result.status_code == 200
    assert result.json()["scores"]["positive"] > 0.5
