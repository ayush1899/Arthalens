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


def test_cautious_weights_respect_costs_and_history():
    from app.ml.stock_transfer import cautious_weights

    scores = np.zeros((42, 4))
    scores[0] = [-0.001, 0, 0, 0.001]
    scores[21] = [-0.1, 0, 0.03, 0.07]
    w = cautious_weights(scores, 0.001)
    np.testing.assert_allclose(w[0], 0.25)
    assert w[21][0] < 0.25 < w[21][-1]
    assert min(w[21]) >= 0.7 / 4
    assert max(w[21]) <= 1.3 / 4
    assert w[21].sum() == pytest.approx(1)


def test_tilt_validation_cannot_see_holdout():
    from app.ml.stock_transfer import validate_tilt

    rng = np.random.default_rng(30)
    x = rng.normal(size=(330, 4, 6))
    quotes = rng.uniform(40, 80, size=(330, 4, 2))
    before = validate_tilt(x, quotes, 220, 0.001)
    assert before["enabled"] == (before["tilt"]["return"] > before["equal"]["return"])
    x[220:] = np.nan
    quotes[220:] = np.nan
    assert before == validate_tilt(x, quotes, 220, 0.001)
    assert not validate_tilt(x, quotes, 110, 0.001)["enabled"]


def test_fresh_holdout_and_passive_fallback():
    from app.ml.stock_transfer import audit_transfer
    from scripts.transfer_audit import DEVELOPMENT, FRESH

    assert not set(DEVELOPMENT).intersection(FRESH)
    bars = {s: generate_bars(s, 100, end=date(2025, 1, 1), count=540) for s in "ABCDEFGH"}
    train = {s: bars[s] for s in "ABCDE"}
    test = {s: bars[s] for s in "FGH"}
    report = audit_transfer(train, test, "ABC", "BSE")
    assert report["selected_net"] == report["equal_weight"]
    assert report["equal_gross"]["return"] >= report["equal_weight"]["return"]
