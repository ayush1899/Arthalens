from datetime import date

import numpy as np
import pytest
from app.ml.features_legacy import _rsi
from app.ml.turnover_research import evaluate, forecast, rebalanced
from app.providers.fixtures.generator import generate_bars


def test_future_labels_never_enter_fit():
    rng = np.random.default_rng(35)
    x = rng.normal(size=(200, 3, 4))
    y = rng.normal(size=(200, 3))
    p, v = forecast(x, y, 140, 2, 21)
    y[119:] = 5000
    x[142:] = -5000
    a, b = forecast(x, y, 140, 2, 21)
    np.testing.assert_array_equal(p, a)
    np.testing.assert_array_equal(v, b)


def test_rebalance_charges_only_changes_and_liquidation():
    prices = np.array([[100.0], [110.0], [121.0]])
    w = {0: np.ones(1), 1: np.ones(1)}
    out = rebalanced(prices, w, 0.001)
    assert out["return"] == pytest.approx(1.21 * 0.999 / 1.001 - 1)
    assert rebalanced(prices, {}, 0.001)["return"] == 0
    with pytest.raises(ValueError):
        rebalanced(prices, {0: np.array([1.1])}, 0.001)


def test_short_panel_and_metrics():
    rows = {s: generate_bars(s, 110, end=date(2025, 1, 1), count=400) for s in ["ABC", "XYZ", "DEF"]}
    result = evaluate(rows)
    assert result["daily"]["trades"] <= result["open_close"]["sessions"]
    assert result["swing"]["last_exit"] <= result["end"]
    assert result["swing"]["net"]["return"] <= result["swing"]["gross"]["return"] + 1e-10
    assert not result["production_eligible"]


def test_relative_strength_extremes():
    assert _rsi([100] * 21, 20) == 50
    assert _rsi(list(range(21)), 20) == 100
    assert _rsi(list(range(21, 0, -1)), 20) == 0


def test_recurrent_windows_end_on_decision_and_purge_validation(monkeypatch):
    from app.ml import research_benchmarks as bench
    from app.ml import temporal_research as temporal
    from app.ml.features_legacy import FeatureMatrix
    from app.ml.models import deep_learning

    calls = []

    class Recorder:
        def __init__(self, config):
            pass

        def fit(self, x, y, X_val, y_val, verbose):
            assert x[-1, -1, 0] + 1 < X_val[0, -1, 0]
            self.end = X_val[-1, -1, 0]
            return {"epochs_trained": 1}

        def predict(self, x):
            calls.append((self.end, x[0, -1, 0], x[-1, -1, 0]))
            return np.full((len(x), 3), 1 / 3)

    monkeypatch.setattr(deep_learning, "LSTMModel", Recorder)
    monkeypatch.setattr(deep_learning, "GRUModel", Recorder)
    monkeypatch.setattr(bench, "distribution_benchmark", lambda *args: {})
    monkeypatch.setattr(temporal, "chronos_forecasts", lambda *args: {})
    fm = FeatureMatrix(list(range(201)), [[i] for i in range(201)], [100 + i % 3 for i in range(201)], ["origin"])
    bench.benchmark_optional_models(fm, horizon=1, neutral_band=0.005)
    assert calls == [(158, 160, 199)] * 2
