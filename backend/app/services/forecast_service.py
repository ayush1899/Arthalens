"""Forecast orchestration: features -> walk-forward evidence -> calibrated
forecast with abstention and explainability. Never promises outcomes."""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any, cast

from app.core.disclaimers import FORECAST
from app.core.indian import now_utc
from app.core.provenance import ProviderMode
from app.ml import backtest
from app.ml.ensemble import CalibratedEnsemble
from app.ml.market_context import classify_regime, fetch_public_market_context
from app.ml.features import FEATURE_NAMES, build_features, make_labels, make_open_gap_labels
from app.models.forecast import (
    SIGNAL_ABSTAIN,
    SIGNAL_BEARISH,
    SIGNAL_BULLISH,
    SIGNAL_NEUTRAL,
)
from app.providers.registry import get_registry

HORIZONS: dict[str, dict[str, Any]] = {
    "1d": {"steps": 1, "neutral_band": 0.005, "label": "next trading session"},
    "5d": {"steps": 5, "neutral_band": 0.015, "label": "next 5 trading sessions"},
    "20d": {"steps": 20, "neutral_band": 0.03, "label": "next 20 trading sessions"},
}

CONFIDENCE_THRESHOLD = 0.85
MIN_OOS_DIRECTIONAL_ACCURACY = 0.85
MAX_ECE_UP = 0.10
MODEL_VERSION = "xgboost-lightgbm-catboost-walkforward-v3"


def _probability_definition(horizon_key: str, neutral_band: float) -> str:
    label = HORIZONS[horizon_key]["label"]
    pct = neutral_band * 100
    return (
        f"Probabilities refer to the close-to-close return over the {label}. "
        f"'Up' means a return above +{pct:.2f}%, 'Down' means below -{pct:.2f}%, "
        f"'Neutral' means within +/-{pct:.2f}%. Estimated by a tree "
        "ensemble. Check calibration and abstention status before interpreting scores."
    )


def generate_forecast(symbol: str, horizon_key: str = "1d", *, seed: int = 42) -> dict:
    if horizon_key not in HORIZONS:
        horizon_key = "1d"
    cfg = HORIZONS[horizon_key]
    horizon = cfg["steps"]
    neutral_band = cfg["neutral_band"]

    registry = get_registry()
    series = registry.historical.get_bars(symbol, end=date.today())
    if not series:
        return _abstain(symbol, horizon_key, ["instrument_unknown_or_no_data"], None)

    bars = [b.model_dump() for b in series.bars]
    provenance = series.provenance
    fm = build_features(bars)
    if len(fm.rows) < 80:
        return _abstain(symbol, horizon_key, ["insufficient_history"], provenance)

    # ---- out-of-sample evidence via walk-forward ----
    wf = backtest.walk_forward(fm, horizon=horizon, neutral_band=neutral_band, seed=seed)
    if wf.get("status") != "ok":
        return _abstain(symbol, horizon_key, ["insufficient_oos_data"], provenance, wf=wf)

    # ---- final model on all labelled rows ----
    labels = make_labels(fm.closes, horizon, neutral_band)
    train_idx = [i for i, y in enumerate(labels) if y is not None]
    X = [fm.rows[i] for i in train_idx]
    y = cast(list[int], [labels[i] for i in train_idx])
    if len(set(y)) < 2:
        return _abstain(symbol, horizon_key, ["insufficient_label_diversity"], provenance, wf=wf)
    model = CalibratedEnsemble(seed=seed, horizon=horizon).fit(X, y)
    regime = classify_regime(fm.closes)
    market_context = {} if provenance.mode == ProviderMode.DEMO else fetch_public_market_context()
    regime["global_context"] = market_context

    x_last = fm.rows[-1]
    xs_last = x_last
    probs = model.predict_proba_one(xs_last)  # [down, up, neutral]
    p_down, p_up, p_neutral = probs

    # ---- abstention logic ----
    abstain_reasons: list[str] = []
    if provenance.is_stale:
        abstain_reasons.append("data_stale")
    if provenance.mode == ProviderMode.DEMO:
        abstain_reasons.append("demo_data")
    if provenance.licence in {"fixture", "unknown"} or provenance.quality != "ok":
        abstain_reasons.append("unverified_or_fixture_source")
    if max(probs) < CONFIDENCE_THRESHOLD:
        abstain_reasons.append("low_confidence")
    if not model.is_calibrated:
        abstain_reasons.append("calibration_unavailable")
    oos_model = wf.get("xgboost_lightgbm_catboost", wf.get("model", {}))
    if oos_model.get("directional_accuracy", 0) < MIN_OOS_DIRECTIONAL_ACCURACY:
        abstain_reasons.append("oos_accuracy_below_threshold")
    if oos_model.get("ece_up", 1.0) > MAX_ECE_UP:
        abstain_reasons.append("calibration_error_too_high")
    if not backtest.beats_baselines(wf):
        abstain_reasons.append("does_not_beat_baselines")
    # out-of-distribution: any standardized feature far in the tail
    if any(not math.isfinite(v) or abs(v) > 1e12 for v in xs_last):
        abstain_reasons.append("out_of_distribution")

    # ---- expected return / interval / scenarios ----
    daily_vol = x_last[FEATURE_NAMES.index("volatility_20")] or 0.01
    sigma_h = daily_vol * math.sqrt(horizon)
    expected_move = (p_up - p_down) * sigma_h
    scenarios = {
        "bull": round(expected_move + sigma_h, 4),
        "base": round(expected_move, 4),
        "bear": round(expected_move - sigma_h, 4),
    }
    return_low = round(expected_move - 1.64 * sigma_h, 4)
    return_high = round(expected_move + 1.64 * sigma_h, 4)
    downside_risk = round(p_down * sigma_h, 4)

    confidence = round(max(probs), 4)
    data_quality = 0.9 if not provenance.is_stale else 0.4
    confidence_score = round(confidence * 10, 1) if model.is_calibrated else None

    aligned_bars = bars[-len(fm.rows) :]
    gap_labels = make_open_gap_labels(
        [float(bar["open"]) for bar in aligned_bars],
        fm.closes,
    )
    gap_wf = backtest.walk_forward(
        fm,
        horizon=1,
        neutral_band=0.001,
        seed=seed,
        label_values=gap_labels,
    )
    gap_train_idx = [i for i, label in enumerate(gap_labels) if label is not None]
    gap_opening_outlook: dict[str, Any] | None = None
    gap_classes = {gap_labels[i] for i in gap_train_idx}
    if gap_wf.get("status") == "ok" and len(gap_train_idx) >= 60 and len(gap_classes) >= 2:
        gap_model = CalibratedEnsemble(seed=seed).fit(
            [fm.rows[i] for i in gap_train_idx],
            cast(list[int], [gap_labels[i] for i in gap_train_idx]),
        )
        gap_probs = gap_model.predict_proba_one(fm.rows[-1])
        gap_confidence = max(gap_probs)
        gap_abstain_reasons: list[str] = []
        if provenance.is_stale:
            gap_abstain_reasons.append("data_stale")
        if provenance.mode == ProviderMode.DEMO or provenance.licence == "fixture":
            gap_abstain_reasons.append("demo_data")
        if provenance.licence == "unknown" or provenance.quality != "ok":
            gap_abstain_reasons.append("unverified_source")
        if not gap_model.is_calibrated:
            gap_abstain_reasons.append("calibration_unavailable")
        if gap_confidence < CONFIDENCE_THRESHOLD:
            gap_abstain_reasons.append("low_confidence")
        if gap_wf["model"].get("directional_accuracy", 0) < MIN_OOS_DIRECTIONAL_ACCURACY:
            gap_abstain_reasons.append("oos_accuracy_below_85pct")
        if not backtest.beats_baselines(gap_wf):
            gap_abstain_reasons.append("does_not_beat_baselines")
        gap_opening_outlook = {
            "direction": ("negative", "positive", "flat")[gap_probs.index(gap_confidence)],
            "probabilities": {
                "negative": round(gap_probs[0], 6),
                "positive": round(gap_probs[1], 6),
                "flat": round(gap_probs[2], 6),
            },
            "confidence_score": round(gap_confidence * 10, 1) if gap_model.is_calibrated else None,
            "confidence_probability_pct": round(gap_confidence * 100, 1) if gap_model.is_calibrated else None,
            "abstained": bool(gap_abstain_reasons),
            "abstain_reasons": gap_abstain_reasons,
            "out_of_sample_performance": gap_wf["model"],
            "label": "Next session opening gap vs previous close",
        }
    elif gap_wf.get("status") == "ok":
        gap_opening_outlook = {
            "direction": "abstain",
            "probabilities": None,
            "confidence_score": None,
            "confidence_probability_pct": None,
            "abstained": True,
            "abstain_reason": "insufficient_opening_gap_class_history",
            "out_of_sample_performance": gap_wf.get("model"),
            "label": "Next session opening gap vs previous close",
        }

    prob_up = round(p_up, 6)
    prob_down = round(p_down, 6)
    prob_neutral = round(p_neutral, 6)
    prob_sum = prob_up + prob_down + prob_neutral
    if prob_sum:
        prob_up /= prob_sum
        prob_down /= prob_sum
        prob_neutral = 1.0 - prob_up - prob_down

    if abstain_reasons:
        signal = SIGNAL_ABSTAIN
    else:
        top = probs.index(max(probs))
        signal = {0: SIGNAL_BEARISH, 1: SIGNAL_BULLISH, 2: SIGNAL_NEUTRAL}[top]

    explanation = _build_explanation(model, x_last, xs_last, wf, horizon_key, provenance)

    return {
        "symbol": symbol.upper(),
        "horizon": horizon_key,
        "horizon_label": cfg["label"],
        "signal": signal,
        "abstained": bool(abstain_reasons),
        "abstain_reasons": abstain_reasons,
        "probabilities": {
            "up": round(prob_up, 6),
            "down": round(prob_down, 6),
            "neutral": round(prob_neutral, 6),
        },
        "probability_definition": _probability_definition(horizon_key, neutral_band),
        "calibrated": model.is_calibrated,
        "expected_return": round(expected_move, 4),
        "prediction_interval_90pct": [return_low, return_high],
        "expected_volatility": round(sigma_h, 4),
        "downside_risk": downside_risk,
        "scenarios": scenarios,
        "model_confidence": confidence,
        "confidence_score": confidence_score,
        "confidence_scale": "0-10; top calibrated class probability multiplied by 10, not a success rate",
        "latest_close": fm.closes[-1],
        "latest_bar_date": series.bars[-1].bar_date.isoformat(),
        "opening_outlook": gap_opening_outlook,
        "data_quality_score": data_quality,
        "model_version": MODEL_VERSION,
        "created_at": now_utc().isoformat(),
        "expires_at": (now_utc() + timedelta(days=max(1, horizon))).isoformat(),
        "out_of_sample_performance": wf,
        "explanation": explanation,
        "invalidation_conditions": [
            "A corporate action (split/bonus/dividend) not yet reflected in prices.",
            "A material news event or exchange filing after this timestamp.",
            "A market regime shift (volatility spike) beyond the training range.",
            "Data becoming stale or the provider degrading.",
        ],
        "provenance": provenance.model_dump(mode="json"),
        "market_regime": regime,
        "model_ensemble": {"weights": model.model_weights, "oos_model_diagnostics": model.model_metrics,
                           "models": sorted(model.models)},
        "model_regime": regime,
        "market_context": market_context,
        "disclaimer": FORECAST,
    }


def _build_explanation(model, x_last, xs_last, wf, horizon_key, provenance) -> dict:
    # TreeSHAP attribution for the 'up' class (not calibrated-probability or causal)
    contrib = model.feature_contributions(xs_last)[1]
    paired = sorted(zip(FEATURE_NAMES, contrib, strict=True), key=lambda kv: kv[1], reverse=True)
    positives = [{"feature": f, "contribution": round(c, 4)} for f, c in paired if c > 0][:4]
    negatives = [{"feature": f, "contribution": round(c, 4)} for f, c in paired if c < 0][-4:]
    return {
        "definition": _probability_definition(horizon_key, HORIZONS[horizon_key]["neutral_band"]),
        "model_version": MODEL_VERSION,
        "data_window_bars": wf.get("n_oos"),
        "primary_positive_factors": positives,
        "primary_negative_factors": negatives,
        "important_features": FEATURE_NAMES,
        "same_horizon_performance": wf.get("model"),
        "baseline_comparison": wf.get("baselines"),
        "calibration_curve": wf.get("reliability_curve"),
        "confidence_limitations": (
            "TreeSHAP attributions decompose raw model margins, not calibrated probabilities, "
            "and do not imply causation. "
            "Confidence is the top calibrated class probability, not a forecast success rate. "
            "Performance metrics are historical out-of-sample results and may not hold in future regimes."
        ),
        "data_source_timestamps": {
            "market_timestamp": provenance.market_timestamp.isoformat() if provenance.market_timestamp else None,
            "retrieved_at": provenance.retrieved_at.isoformat(),
        },
        "known_missing_information": [
            "Point-in-time fundamentals",
            "Live corporate-action adjustments",
            "Verified intraday news flow",
        ],
        "ai_usage": "Forecast uses an isotonic-calibrated XGBoost ensemble with walk-forward model comparisons.",
    }


def _abstain(symbol, horizon_key, reasons, provenance, wf=None) -> dict:
    cfg = HORIZONS.get(horizon_key, HORIZONS["1d"])
    return {
        "symbol": symbol.upper(),
        "horizon": horizon_key,
        "horizon_label": cfg["label"],
        "signal": SIGNAL_ABSTAIN,
        "abstained": True,
        "abstain_reasons": reasons,
        "message": "Insufficient confidence - no actionable signal.",
        "probabilities": None,
        "model_version": MODEL_VERSION,
        "created_at": now_utc().isoformat(),
        "out_of_sample_performance": wf,
        "provenance": provenance.model_dump(mode="json") if provenance else None,
        "disclaimer": FORECAST,
    }
