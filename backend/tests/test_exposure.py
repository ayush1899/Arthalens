import json
from pathlib import Path

import numpy as np
import pytest
from app.ml.exposure import risk_replay
from app.ml.features_legacy import FEATURE_NAMES
from app.ml.sector_transfer import compare
from app.providers.fixtures.generator import generate_bars
from scripts.sector_audit import END, FRESH, HELD, OLD, TRAIN, summary


def test_cash_and_costs():
    raw = np.zeros((42, 3, len(FEATURE_NAMES)))
    raw[21:, :, FEATURE_NAMES.index("ret_63")] = 1
    opens = np.ones((43, 3))
    results, exposure = risk_replay(raw, np.zeros((42, 3)), opens, 0.001)
    assert exposure == [0.5, 1]
    assert results["managed"] == results["matched"]
    assert results["managed"]["stress"]["return"] < results["managed"]["net"]["return"] < 0
    raw[21:, :, FEATURE_NAMES.index("volatility_20")] = 0.04
    assert risk_replay(raw, np.zeros((42, 3)), opens, 0.001)[1] == pytest.approx([0.5, 0.2 / (0.04 * np.sqrt(252))])


def test_issuer_and_time_split():
    assert not set(FRESH) & set(TRAIN + OLD + HELD)
    rows = json.loads((Path(__file__).parents[1] / "scripts/earnings_v9.json").read_bytes())
    assert all(r["period"] < r["forecast_day"] < r["available_after"] for r in rows)
    train = {k: generate_bars(k, 100, end=END, count=560) for k in ["INFY", "MARICO", "HCLTECH"]}
    test = {k: generate_bars(k, 100, end=END, count=560)[-372:] for k in "XYZ"}
    report, models = compare(train, test, [], {}, [], [], 84, rows)
    assert len(report["training_quarters"]) == 4
    assert len(report["exposure"]) == 4 and "matched" in summary({"NSE": report}, {})
    assert len(report["attribution"]) == 4
    assert report["attribution"][0]["entry"] == report["entry"]
    assert report["direction"]["earnings_only_change"]["accuracy"] >= 0
    followup = json.loads((Path(__file__).parents[1] / "scripts/earnings_followup.json").read_bytes())
    test["TATAELXSI"] = test.pop("Z")
    replay, frozen = compare(train, test, [], {}, [], [], 84, rows + followup)
    assert models == frozen and replay["test_forecast_days"] > 0
    test["X"] = generate_bars("V", 100, end=END, count=560)[-372:]
    assert models == compare(train, test, [], {}, [], [], 84, rows)[1]
