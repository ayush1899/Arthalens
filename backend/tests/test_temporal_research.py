import numpy as np
import pandas as pd
from app.ml.temporal_research import chronos_forecasts, filtered_regimes, online_blend, tft_forecasts


def test_hmm_prefix_and_delayed_ensemble():
    p = 100 * np.exp(np.random.default_rng(8).normal(0, 0.01, 120).cumsum())
    a, low, high = filtered_regimes(p, 60)
    assert high >= low and np.all((a >= 0) & (a <= 1))
    p[96:] *= 2
    b, _, _ = filtered_regimes(p, 60)
    np.testing.assert_allclose(a[:96], b[:96])
    forecasts = np.tile([0, 0.02], (20, 1))
    ids = np.arange(70, 90)
    wa = online_blend(a, forecasts, np.zeros(20), ids, 5)
    wb = online_blend(a, forecasts, np.ones(20) * 0.02, ids, 5)
    np.testing.assert_allclose(wa[:6], wb[:6])
    assert wa[6, 0] > wb[6, 0]
    np.testing.assert_allclose(wa.sum(1), 1)


def test_chronos_window_contract():
    class Pipeline:
        def predict_df(self, context, **kwargs):
            assert context.target.iloc[-1] == 100
            assert kwargs["prediction_length"] == 2
            return pd.DataFrame({"0.1": [98], "0.5": [101], "0.9": [104]})

    result = chronos_forecasts(np.arange(1.0, 103.0), np.array([99]), 2, Pipeline())
    assert result["coverage_80"] == 1


def test_tft_forecasts():
    x = np.random.default_rng(33).normal(size=(90, 4))
    p = 100 * np.exp(x[:, 0] * 0.01)
    q = tft_forecasts(x, p, np.arange(65), np.arange(69, 85), 3, epochs=1)
    assert q.shape == (16, 3)
    assert np.all(np.diff(q, axis=1) >= 0)
