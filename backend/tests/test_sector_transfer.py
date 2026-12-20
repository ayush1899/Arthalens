import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from app.ml.bank_transfer import financial_features
from app.ml.sector_transfer import compare
from scripts.bank_audit import HELD as OLD
from scripts.bank_audit import TRAIN
from scripts.sector_history import END, HELD, holdout

ROWS = json.loads((Path(__file__).parents[1] / "scripts" / "sector_results.json").read_text())


def test_coverage_and_embargo():
    assert not set(HELD).intersection(TRAIN + OLD)
    for row in ROWS:
        after = date.fromisoformat(row["available_after"])
        days = [after + timedelta(days=d) for d in (-1, 0, 1, 100, 101)]
        x, coverage = financial_features([row["symbol"]], days, ROWS, "sales")
        assert len(coverage) == 1
        assert not x[[0, 1, 4]].any()
        assert x[2, 0, 1] == pytest.approx(row["pat"] / row["sales"])
        assert x[3, 0, 3] == int("estimate" in row)
        if "estimate" not in row:
            assert not x[:, :, 3:].any()
        else:
            assert abs(x[2, 0, 5]) > abs(x[3, 0, 5])


def test_invalid_input():
    for rows in ([ROWS[0]] * 2, [dict(ROWS[0], sales=0)], [dict(ROWS[0], forecast_day=ROWS[0]["available_after"])]):
        with pytest.raises(ValueError):
            financial_features([], [], rows, "sales")
    with pytest.raises(ValueError, match="partition"):
        compare({"X": []}, {"X": []}, [], {}, [], [], 84)
    with pytest.raises(ValueError, match="reference"):
        holdout("NSE", [END], {}, True)


def test_preview_precedes_release_even_with_extra_embargo():
    # Publication days from the linked releases, independent of the later model cutoff.
    publication = {
        "ASIANPAINT": "05-29",
        "BRITANNIA": "05-07",
        "DABUR": "05-07",
        "COLPAL": "05-22",
        "DMART": "05-02",
        "WIPRO": "04-16",
        "ADANIPORTS": "07-29",
        "TATACONSUM": "07-24",
        "POLYCAB": "07-16",
    }
    for row in ROWS:
        released = "2026-" + publication[row["symbol"]]
        assert row["period"] < released <= row["available_after"]
        if "estimate" in row:
            assert row["forecast_day"] < released


def test_extra_warmup_does_not_extend_holdout():
    from app.providers.fixtures.generator import generate_bars
    from scripts.sector_audit import summary

    train = {k: generate_bars(k, 100, end=END, count=560) for k in "ABCDEF"}
    test = {k: generate_bars(k, 100, end=END, count=560)[-372:] for k in "GHI"}
    report, models = compare(train, test, [], {}, [], ROWS, 84)
    assert report["decision"] == str(test["G"][-86]["bar_date"])
    assert report["last_label"] < report["decision"] < report["entry"]
    assert "control" in summary({"NSE": report}, {})
    test["I"] = generate_bars("Z", 100, end=END, count=560)[-372:]
    assert models == compare(train, test, [], {}, [], ROWS, 84)[1]
