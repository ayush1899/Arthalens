from datetime import date, timedelta

import numpy as np
import pytest
from app.ml.event_transfer import design, events
from app.ml.features_legacy import FEATURE_NAMES
from scripts.event_audit import FRESH, PRIOR


def test_release_lags_and_missingness():
    assert not set(FRESH) & set(PRIOR)
    days = [date(2025, 5, 1) + timedelta(days=i) for i in range(130)]
    release = {
        "symbol": "X",
        "published": "2025-05-02",
        "period": "2025-03-31",
        "profit": 110,
        "prior_profit": 100,
        "revenue": 1000,
        "source": "https://example.org",
        "estimate": 80,
        "estimate_day": "2025-04-30",
        "estimate_source": "https://example.org",
    }
    a = events(["X", "Y"], days, [release], {days[1]: (300, -40)})
    assert not a[:2].any()
    assert a[2, 0, 2] == pytest.approx(0.1)
    assert a[2, 0, 8] == pytest.approx(0.375)
    assert a[2, 1, 4] == 0 and a[2, 1, 7] == 1
    assert not a[-1].any()
    with pytest.raises(ValueError):
        events(["X"], days, [dict(release, estimate_day="2025-05-02")], {})


def test_regime_uses_present_only():
    x = np.zeros((10, 5, len(FEATURE_NAMES)))
    extra = np.zeros((10, 5, 10))
    prefix = design(x, extra)[:6]
    x[6:] = 0.2
    extra[6:] = 7
    np.testing.assert_equal(prefix, design(x, extra)[:6])
