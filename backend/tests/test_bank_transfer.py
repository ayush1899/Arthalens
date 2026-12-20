import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from app.ml.bank_transfer import banking, compare
from app.providers.fixtures.generator import generate_bars
from scripts.bank_audit import HELD, TRAIN, summary


def test_bank_sources_dates_and_universe():
    rows = json.loads((Path(__file__).parents[1] / "scripts/bank_results.json").read_bytes())
    assert len({r["symbol"] for r in rows}) >= 14
    assert sum("estimate" in r for r in rows) >= 30
    assert not set(TRAIN) & set(HELD)
    assert all(r["symbol"] in TRAIN + HELD for r in rows)
    banking(list(TRAIN + HELD), [date(2026, 5, 18)], rows)


def test_earnings_embargo_expiration_and_invalid_estimates():
    days = [date(2026, 5, 15) + timedelta(days=i) for i in range(103)]
    row = {
        "period": "2026-03-31",
        "available_after": "2026-05-15",
        "symbol": "X",
        "nii": 500,
        "pat": 120,
        "results": "https://example.org/result",
        "estimate": 100,
        "forecast_day": "2026-04-01",
        "preview": "https://example.org/pre",
    }
    x, _ = banking(["X", "Y"], days, [row])
    assert not x[0].any() and not x[-1].any() and not x[:, 1].any()
    assert x[1, 0, 4] == pytest.approx(0.2)
    assert x[1, 0, 5] > x[30, 0, 5]
    with pytest.raises(ValueError):
        banking(["X"], days, [dict(row, forecast_day="2026-05-16")])
    with pytest.raises(ValueError):
        banking(["X"], days, [row, row])


def test_frozen_and_split():
    symbols = "ABCDEFGHI"
    train = {k: generate_bars(k, 100, end=date(2025, 1, 1), count=560) for k in symbols[:6]}
    test = {k: generate_bars(k, 100, end=date(2025, 1, 1), count=560)[-380:] for k in symbols[6:]}
    r, m = compare(train, test, "ABC", [], {}, [])
    assert r["last_label"] < r["decision"] < r["entry"]
    assert "blend" in summary({"NSE": r}, {})
    test["I"] = generate_bars("Z", 100, end=date(2025, 1, 1), count=560)[-380:]
    assert m == compare(train, test, "ABC", [], {}, [])[1]
    with pytest.raises(ValueError, match="partition"):
        compare(train, train, "ABC", [], {}, [])
