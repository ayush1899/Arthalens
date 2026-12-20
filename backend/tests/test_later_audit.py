import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest
from app.ml.exposure import half_budget
from app.ml.features_legacy import FEATURE_NAMES
from app.ml.sector_transfer import compare
from app.providers.fixtures.generator import generate_bars
from scripts.later_audit import COUNT, HOLD, SEEN, window


def test_unseen_gate():
    days = [SEEN + timedelta(days=i) for i in range(-400, 44)]
    with pytest.raises(ValueError, match="unseen"):
        window(days, False)
    assert window(days, True) == SEEN
    assert window([*days, SEEN + timedelta(days=44)], False) > SEEN


def test_budget_and_cost():
    quotes = np.ones((43, 3))
    quotes[-1] = 1.1
    raw = np.zeros((42, 3, len(FEATURE_NAMES)))
    plans = half_budget(raw, np.zeros((42, 3)), quotes, 0.001)
    assert plans["defensive"] == plans["half_candidate"] == plans["half_equal"]
    assert plans["defensive"]["gross"]["return"] == pytest.approx(0.05)
    assert plans["defensive"]["net"]["return"] < 0.05


def test_later_cutoff_and_freeze():
    rows = json.loads((Path(__file__).parents[1] / "scripts/september_results.json").read_bytes())
    assert all(r["symbol"] in HOLD and r["period"] < r["forecast_day"] < r["available_after"] for r in rows)
    train = {s: generate_bars(s, 100, end=SEEN, count=560) for s in "XYZ"}
    test = {s: generate_bars(s, 100, end=SEEN, count=560)[-372:] for s in HOLD[:4]}
    r, m = compare(train, test, [], {}, [], [], COUNT, rows, defensive=True)
    assert r["last_label"] < r["decision"] < r["entry"]
    assert len(r["attribution"]) == 2 and "defensive" in r["portfolios"]
    test["TCS"] = generate_bars("K", 100, end=SEEN, count=560)[-372:]
    assert m == compare(train, test, [], {}, [], [], COUNT, rows, defensive=True)[1]
