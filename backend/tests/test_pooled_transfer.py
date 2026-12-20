import numpy as np
import pytest
from app.ml.features_legacy import FEATURE_NAMES
from app.ml.pooled_transfer import bounds, choose, run
from scripts.pooled_audit import HOLDOUT, TRAIN, summary


def test_universe_and_boundaries():
    assert not set(TRAIN) & set(HOLDOUT)
    assert len(set(HOLDOUT)) == 23
    with pytest.raises(ValueError, match="Insufficient"):
        bounds(200, "BSE")


def test_rejects_one_sided_validation_win():
    q = np.ones((128, 4, 2))
    q[1:, 0, 0] = np.r_[np.linspace(1, 2, 64), np.linspace(1.99, 1.8, 63)]
    s = np.tile([0.05, 0, 0, 0], (126, 1))
    choice = choose({"p": np.full_like(s, 0.5)}, {"tilt": s}, q)
    assert choice["split_excess"][0]["tilt"] > 0 > choice["split_excess"][1]["tilt"]
    assert choice["allocation"] == "equal"
    q[1:, 0, 0] = np.linspace(1, 2, 127)
    assert choose({"p": np.full_like(s, 0.5)}, {"tilt": s}, q)["allocation"] == "tilt"


def test_no_transfer_or_timing_leakage():
    rng = np.random.default_rng(22)
    days = list(range(357))
    x = rng.uniform(-0.02, 0.03, (357, 9, len(FEATURE_NAMES)))
    q = rng.uniform(80, 120, (357, 9, 2))
    args = (list("ABCDEF"), days, x[:, :6], q[:, :6], "ABCD", list("GHI"), x[:, 6:], q[:, 6:], "BSE")
    for end, names in [(0, "ABCD"), (-1, "AG")]:
        with pytest.raises(ValueError, match="overlap"):
            run(*args, source={"end": end, "names": names})
    first, _, inner = run(*args)
    start = bounds(len(days), "BSE")[1]
    x[start:, :6] = np.nan
    q[start:, :6] = np.nan
    assert run(*args)[0] == first
    inner["end"] = -1
    report = run(*args, source=inner)[0]
    assert "transfer" in report["direction"]
    assert "BSE" in summary({"BSE": report}, {})
