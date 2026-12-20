"""Opt-in smoke tests. Explicitly run this file to contact public reference providers."""

import pytest
from app.providers.dhan_history import resolve


@pytest.mark.parametrize("kind,symbol", [("equity", "RELIANCE"), ("index", "India VIX"), ("nav", "125497")])
def test_reference_api(client, auth_headers, kind, symbol):
    response = client.get(
        "/api/intelligence/reference", params={"kind": kind, "symbol": symbol}, headers=auth_headers()
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data["rows"]) > 1
    assert data["rows"][0]["date"] < data["rows"][-1]["date"]
    assert response.headers["cache-control"] == "private, no-store"
    if kind == "equity" and data["next_end_date"]:
        previous = client.get(
            "/api/intelligence/reference",
            params={"kind": kind, "symbol": symbol, "end": data["next_end_date"]},
            headers=auth_headers(),
        )
        assert previous.status_code == 200
        assert previous.json()["rows"][-1]["date"] < data["rows"][0]["date"]


def test_dhan_reference():
    assert resolve("RELIANCE", "NSE")[1] == resolve("RELIANCE", "BSE")[1] == "INE002A01018"
