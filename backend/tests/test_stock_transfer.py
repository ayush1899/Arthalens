from datetime import date

import numpy as np
import pytest
from app.ml.stock_transfer import allocation, evaluate, fit_frozen, predict_frozen, score
from app.providers.fixtures.generator import generate_bars
from scripts.private_equity_fit import forward_adjust


def test_no_future_training_data():
    rng = np.random.default_rng(33)
    x = rng.normal(size=(300, 5, 6))
    q = rng.uniform(40, 80, size=(300, 5, 2))
    model = fit_frozen(x, q, 180)
    x[180:] = -100
    q[180:] = 1e7
    assert model == fit_frozen(x, q, 180)
    assert model["return_examples"] == 5 * (180 - 22)
    assert model["direction_examples"] == 5 * 179
    p, s = predict_frozen(model, x[:10])
    assert p.shape == s.shape == (10, 5)
    assert np.all((p >= 0) & (p <= 1))


def test_holdout_does_not_change_model():
    names = list("ABCDEFGH")
    bars = {s: generate_bars(s, 100, end=date(2025, 1, 1), count=550) for s in names}
    train = {s: bars[s] for s in names[:5]}
    test = {s: bars[s] for s in names[5:]}
    with pytest.raises(ValueError, match="split"):
        evaluate(train, train, names[:3], "BSE")
    r = evaluate(train, test, names[:3], "BSE")
    assert r["models"]["expanded"]["last_label"] < r["decision"] < r["first_fill"]
    assert r["results"]["expanded"]["blocks"] == 6
    assert score(r["models"], test, "BSE") == r
    with pytest.raises(ValueError, match="Frozen"):
        score(r["models"], train, "BSE")
    low, high = r["accuracy_change_interval"]
    assert -1 <= low <= high <= 1
    test["H"] = generate_bars("Z", 90, end=date(2025, 1, 1), count=550)
    assert evaluate(train, test, names[:3], "BSE")["model_digest"] == r["model_digest"]


def test_equal_score_ties():
    np.testing.assert_allclose(allocation(np.zeros(5)), np.ones(5) / 5)
    w = allocation(np.arange(7))
    assert w.sum() == pytest.approx(1)
    assert w.min() > 0 and w[-1] > w[0]


@pytest.mark.parametrize("subject", ["Bonus Debentures", "Bonus Preference Shares 21:1"])
def test_simultaneous_split_bonus_and_other_securities(subject):
    bars = [
        dict.fromkeys(["open", "high", "low", "close"], p) | {"bar_date": date(2024, 1, i), "volume": 100}
        for i, p in enumerate([100, 25, 25], 1)
    ]
    record = {
        "symbol": "ABC",
        "exchange": "NSE",
        "ex_date": "2024-01-02",
        "type": "split",
        "face_value_from": 2,
        "face_value_to": 1,
        "ratio_num": 1,
        "ratio_den": 1,
        "raw_subject": "Bonus 1:1 and split",
    }
    adjusted, events = forward_adjust(
        bars, [record, dict(record, type="bonus", ex_date="2024-01-03", raw_subject=subject)], "NSE", "ABC"
    )
    assert events == {"2024-01-02": 4}
    assert adjusted[-1]["close"] == 100
