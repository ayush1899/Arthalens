from datetime import date

import numpy as np
import pytest
from app.ml.features_legacy import FEATURE_NAMES
from app.ml.signal_transfer import experiment, replay, signals, validate
from app.providers.fixtures.generator import generate_bars
from scripts.signal_audit import HOLDOUT, PRIOR, TRAIN, summary


def test_issuer_partition():
    assert set(PRIOR) < set(TRAIN)
    assert not set(HOLDOUT) & set(TRAIN)
    assert len(set(HOLDOUT)) == 18


def test_causal_features_and_validation():
    rng = np.random.default_rng(81)
    raw = rng.uniform(-0.02, 0.03, (320, 6, len(FEATURE_NAMES)))
    quotes = rng.uniform(95, 105, (320, 6, 2))
    before = validate(raw, quotes, 220, 0.001)
    prefix = signals(raw)[:220]
    raw[220:] = 0.7
    quotes[220:] = 1e8
    np.testing.assert_allclose(prefix, signals(raw)[:220])
    assert validate(raw, quotes, 220, 0.001) == before
    assert before["portfolio"] == max(before["portfolios"], key=lambda k: before["portfolios"][k]["stress"]["return"])


def test_replay_break_even():
    result = replay({"flat": np.zeros((42, 5))}, np.ones((43, 5)), 0.001)
    assert result["flat"] == result["equal"]
    assert result["flat"]["net"]["return"] == pytest.approx((1 - 0.001) / (1 + 0.001) - 1)


def test_held_out_labels_do_not_change_fits():
    bars = {s: generate_bars(s, 100, end=date(2025, 1, 1), count=600) for s in "ABCDEFGHI"}
    train = {s: bars[s] for s in "ABCDEF"}
    test = {s: bars[s] for s in "GHI"}
    with pytest.raises(ValueError, match="issuer"):
        experiment(train, train, "ABCD", "BSE")
    a, first = experiment(train, test, "ABCD", "BSE")
    test["G"] = generate_bars("Z", 130, end=date(2025, 1, 1), count=600)
    b, second = experiment(train, test, "ABCD", "BSE")
    assert a["validation"] == b["validation"]
    assert first[:2] == second[:2]
    assert first[2].get_booster().save_raw() == second[2].get_booster().save_raw()
    assert a["last_train_label"] < a["decision"] < a["entry"]
    assert a["digest"] != b["digest"]
    assert "BSE" in summary({"BSE": a}, {})
