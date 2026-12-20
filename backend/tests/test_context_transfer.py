from datetime import date, timedelta

import numpy as np
import pytest
from app.ml.context_transfer import CUTOFF, experiment
from app.ml.features_legacy import FEATURE_NAMES
from scripts.context_audit import FRESH, UNIVERSE, forward


def sample():
    rng = np.random.default_rng(40)
    days = [date.fromisoformat(CUTOFF["BSE"]) + timedelta(days=i - 229) for i in range(357)]
    raw = rng.uniform(-0.02, 0.03, (len(days), 9, len(FEATURE_NAMES)))
    prices = rng.uniform(90, 110, (len(days), 9, 2))
    return list("ABCDEF"), days, raw[:, :6], prices[:, :6], list("GHI"), raw[:, 6:], prices[:, 6:]


def test_time_and_issuer_boundaries():
    assert not set(FRESH) & set(UNIVERSE)
    args = sample()
    first = experiment(*args, "ABCD", "BSE")
    assert first["last_label"] < first["decision"] < first["entry"] < first["exit"] < CUTOFF["BSE"]
    args[2][164:] = np.nan
    args[3][164:] = np.nan
    args[5][229:] = np.nan
    args[6][229:] = np.nan
    assert experiment(*args, "ABCD", "BSE") == first
    with pytest.raises(ValueError, match="issuer"):
        experiment(*args, "ABCDEFG", "BSE")


def test_forward_forecasts_only_use_last_held_session():
    names, days, x, q, held, test, _ = sample()
    pending, _ = forward(names, days, x, q, held, test)
    assert pending["outcome"] == "pending"
    assert pending["last_label"] < pending["as_of"]
    assert sum(pending["next_open_weights"]) == pytest.approx(1)
    assert all(0 <= p <= 1 for p in pending["next_close_up"])
    x[-1] = np.nan
    q[-1] = np.nan
    test[:-1] = np.nan
    assert forward(names, days, x, q, held, test)[0] == pending


def test_forward_scoring_requires_actual_prices():
    from scripts.score_context import score

    snapshot = {
        "held": ["ABC", "XYZ"],
        "as_of": "0",
        "anchor": [10, 10],
        "next_close_up": [0.8, 0.2],
        "next_open_weights": [0.6, 0.4],
    }
    panel = {
        k: [{"bar_date": str(i), "open": 10, "close": 10 if not i else price} for i in range(23)]
        for k, price in zip(snapshot["held"], [11, 9], strict=True)
    }
    assert score(snapshot, {k: v[:1] for k, v in panel.items()})["direction"] is None
    incomplete = score(snapshot, {k: v[:22] for k, v in panel.items()})
    assert incomplete["direction"]["accuracy"] == 1
    assert incomplete["portfolio"] is None
    complete = score(snapshot, panel)["portfolio"]
    assert complete["model"]["return"] == pytest.approx(complete["equal"]["return"])
    snapshot["anchor"][0] = 12
    with pytest.raises(ValueError, match="anchor"):
        score(snapshot, panel)
