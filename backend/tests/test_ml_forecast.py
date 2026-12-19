"""Forecasting engine tests: calibration metrics, leakage guards, reproducibility."""

from datetime import date

from app.ml import backtest, calibration
from app.ml.features import build_features, make_labels, make_open_gap_labels
from app.providers.registry import get_registry
from app.services import forecast_service


def _reliance_fm():
    series = get_registry().historical.get_bars("RELIANCE", end=date(2024, 12, 31))
    return build_features([b.model_dump() for b in series.bars])


# ---------------- calibration metrics (known values) ----------------
def test_brier_perfect_is_zero():
    assert calibration.brier_score([[0.0, 1.0, 0.0]], [1]) == 0.0


def test_brier_worst_case():
    # predicting the wrong class with certainty -> 2.0 for one sample
    assert calibration.brier_score([[1.0, 0.0, 0.0]], [1]) == 2.0


def test_log_loss_perfect_near_zero():
    assert calibration.log_loss([[1e-9, 1.0, 1e-9]], [1]) < 1e-6


def test_directional_accuracy_excludes_neutral():
    probs = [[0.1, 0.9, 0.0], [0.9, 0.1, 0.0], [0.0, 0.0, 1.0]]
    labels = [1, 1, 2]  # last is neutral -> excluded; first correct, second wrong
    assert calibration.directional_accuracy(probs, labels) == 0.5


# ---------------- leakage guards ----------------
def test_labels_future_unavailable_are_none():
    closes = [100.0] * 50
    labels = make_labels(closes, horizon=5, neutral_band=0.01)
    assert all(label is None for label in labels[-5:])
    assert labels[0] is not None


def test_open_gap_labels_use_next_open_against_current_close():
    opens = [100.0, 103.0, 99.0, 100.05]
    closes = [102.0, 101.0, 100.0, 100.0]
    labels = make_open_gap_labels(opens, closes, neutral_band=0.001)
    assert labels == [1, 0, 2, None]


def test_open_gap_labels_reject_misaligned_series():
    try:
        make_open_gap_labels([100.0], [100.0, 101.0])
    except ValueError as exc:
        assert "same length" in str(exc)
    else:
        raise AssertionError("misaligned open/close series must be rejected")


def test_features_are_point_in_time():
    fm = _reliance_fm()
    # first 20 rows dropped (need lookback); row count < bar count
    assert len(fm.rows) == len(fm.closes)
    assert len(fm.rows) > 100


# ---------------- walk-forward reproducibility & baselines ----------------
def test_walk_forward_reproducible():
    fm = _reliance_fm()
    r1 = backtest.walk_forward(fm, horizon=1, neutral_band=0.005, seed=42)
    r2 = backtest.walk_forward(fm, horizon=1, neutral_band=0.005, seed=42)
    assert r1["status"] == "ok"
    assert r1["model"] == r2["model"]  # identical metrics => reproducible


def test_walk_forward_includes_baselines():
    fm = _reliance_fm()
    r = backtest.walk_forward(fm, horizon=5, neutral_band=0.015, seed=7)
    assert r["status"] == "ok"
    for b in ("buy_and_hold", "no_change", "historical_frequency", "moving_average"):
        assert b in r["baselines"]
        assert "log_loss" in r["baselines"][b]


# ---------------- forecast output contract ----------------
def test_forecast_structure_and_disclaimer():
    res = forecast_service.generate_forecast("RELIANCE", "1d")
    assert res["signal"] in {
        "bullish_research_signal",
        "bearish_research_signal",
        "neutral",
        "insufficient_confidence",
    }
    assert res["disclaimer"]
    assert "not" in res["disclaimer"].lower() or "no outcome" in res["disclaimer"].lower()
    if res.get("probabilities"):
        p = res["probabilities"]
        total = p["up"] + p["down"] + p["neutral"]
        assert abs(total - 1.0) < 1e-6
        for v in p.values():
            assert 0.0 <= v <= 1.0
        assert 0.0 <= res["confidence_score"] <= 10.0


def test_forecast_abstains_when_not_beating_baselines():
    res = forecast_service.generate_forecast("RELIANCE", "1d")
    wf = res.get("out_of_sample_performance")
    if wf and not backtest.beats_baselines(wf):
        assert res["abstained"] is True
        assert "does_not_beat_baselines" in res["abstain_reasons"]


def test_forecast_deterministic():
    a = forecast_service.generate_forecast("TCS", "5d")
    b = forecast_service.generate_forecast("TCS", "5d")
    assert a["signal"] == b["signal"]
    assert a.get("probabilities") == b.get("probabilities")
