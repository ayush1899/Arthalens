"""Persistent prediction outcomes and transparent self-learning calibration."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import DataMode, settings
from app.core.indian import IST, now_utc
from app.models.forecast import Forecast, ForecastOutcome
from app.models.market import Instrument
from app.providers.registry import get_registry


def _class_for_return(value: float, neutral_band: float) -> str:
    if abs(value) <= neutral_band:
        return "neutral"
    return "up" if value > 0 else "down"


def same_mode(provenance: dict) -> bool:
    # Unlabelled historic records are confined to the isolated demo database.
    if settings.data_mode == DataMode.DEMO:
        return not provenance or provenance.get("mode") == "DEMO"
    return (
        provenance.get("mode") in {"LIVE", "DELAYED"}
        and provenance.get("licence") != "fixture"
        and provenance.get("collection_mode", provenance.get("mode")) == settings.data_mode.value
    )


def matured_session(bars, anchor, created, horizon, now):
    """Do not resolve an unfinished session or substitute a shorter horizon."""
    from datetime import time

    ordered = sorted(bars, key=lambda bar: bar.bar_date)
    eligible = [bar for bar in ordered if bar.bar_date > anchor]
    if len({bar.bar_date for bar in eligible}) != len(eligible) or len(eligible) < horizon:
        return None
    target = eligible[horizon - 1]
    close = datetime.combine(target.bar_date, time(15, 30), tzinfo=IST)
    if not created < close <= now:
        return None
    return target


def evaluate_expired_forecasts(db: Session) -> dict[str, Any]:
    """Evaluate stored forecasts once each and persist their realised outcomes."""
    now = now_utc()
    pending = db.scalars(
        select(Forecast).where(Forecast.expires_at <= now).where(~Forecast.id.in_(select(ForecastOutcome.forecast_id)))
    ).all()

    evaluated = 0
    skipped = 0
    cache = {}
    for forecast in pending:
        if not same_mode(forecast.provenance):
            skipped += 1
            continue
        instrument = db.get(Instrument, forecast.instrument_id)
        if not instrument:
            skipped += 1
            continue

        explanation = forecast.explanation or {}
        base_close = explanation.get("learning", {}).get("base_close")
        if base_close is None:
            skipped += 1
            continue

        anchor = explanation.get("learning", {}).get("base_session")
        if not anchor or base_close <= 0:
            skipped += 1
            continue
        start = date.fromisoformat(anchor)
        key = (instrument.symbol, start)
        if key not in cache:
            cache[key] = get_registry().historical.get_bars(
                instrument.symbol, start=start, end=now.astimezone(IST).date()
            )
        series = cache[key]
        if (
            not series
            or series.provenance.mode.value != forecast.provenance.get("mode")
            or series.provenance.provider_name != forecast.provenance.get("provider_name")
        ):
            skipped += 1
            continue
        actual_bar = matured_session(
            series.bars, start, forecast.created_at, {"1d": 1, "5d": 5, "20d": 20}[forecast.horizon], now
        )
        if actual_bar is None:
            continue
        realised_return = actual_bar.close / float(base_close) - 1.0
        band = {"1d": 0.005, "5d": 0.015, "20d": 0.03}[forecast.horizon]
        actual_direction = _class_for_return(realised_return, band)

        predicted_direction = {
            "bullish_research_signal": "up",
            "bearish_research_signal": "down",
            "neutral": "neutral",
            "insufficient_confidence": None,
        }.get(forecast.signal)
        correct = None if predicted_direction is None or forecast.abstained else predicted_direction == actual_direction
        db.add(
            ForecastOutcome(
                forecast_id=forecast.id,
                realized_return=realised_return,
                realized_direction=actual_direction,
                correct=correct,
                evaluated_at=now,
            )
        )
        evaluated += 1
    db.commit()

    return {
        "evaluated": evaluated,
        "skipped": skipped,
        "pending": len(pending) - evaluated - skipped,
        "evaluated_at": now.isoformat(),
    }


def learning_status(db: Session, symbol: str | None = None, horizon: str | None = None) -> dict[str, Any]:
    """Return transparent live-learning metrics and recent outcome evidence."""
    instrument_ids = None
    if symbol:
        instruments = db.scalars(select(Instrument).where(Instrument.symbol == symbol.upper())).all()
        instrument_ids = [instrument.id for instrument in instruments]

    forecasts = select(Forecast)
    if instrument_ids is not None:
        forecasts = forecasts.where(Forecast.instrument_id.in_(instrument_ids))
    if horizon:
        forecasts = forecasts.where(Forecast.horizon == horizon)
    forecast_rows = [row for row in db.scalars(forecasts) if same_mode(row.provenance)]
    forecast_ids = [forecast.id for forecast in forecast_rows]
    if not forecast_ids:
        return _empty_learning_status(symbol, horizon)

    outcomes = db.scalars(
        select(ForecastOutcome)
        .where(ForecastOutcome.forecast_id.in_(forecast_ids))
        .order_by(ForecastOutcome.evaluated_at.desc())
    ).all()

    by_forecast = {forecast.id: forecast for forecast in forecast_rows}
    scored = [outcome for outcome in outcomes if outcome.correct is not None]
    correct = sum(bool(outcome.correct) for outcome in scored)
    total = len(scored)
    accuracy = correct / total if total else None

    interval_errors = [
        (f.return_low <= o.realized_return <= f.return_high, f.return_high - f.return_low)
        for o in outcomes
        for f in (by_forecast[o.forecast_id],)
        if o.realized_return is not None and f.return_low is not None and f.return_high is not None
    ]
    brier_values: list[float] = []
    calibration_bins: list[dict[str, Any]] = []
    bins: dict[int, list[tuple[float, int]]] = {index: [] for index in range(10)}
    for outcome in scored:
        forecast = by_forecast[outcome.forecast_id]
        actual_index = {"down": 0, "up": 1, "neutral": 2}.get(outcome.realized_direction or "", 2)
        probabilities = [
            forecast.prob_down or 0.0,
            forecast.prob_up or 0.0,
            forecast.prob_neutral or 0.0,
        ]
        actual_one_hot = [1.0 if index == actual_index else 0.0 for index in range(3)]
        brier_values.append(
            sum((predicted - actual) ** 2 for predicted, actual in zip(probabilities, actual_one_hot, strict=True))
        )
        predicted = max(probabilities)
        confidence_bin = min(9, int(predicted * 10))
        bins[confidence_bin].append((predicted, 1 if outcome.correct else 0))

    for index, records in bins.items():
        if records:
            calibration_bins.append(
                {
                    "confidence_bucket": f"{index}-{index + 1}",
                    "average_confidence": round(sum(record[0] for record in records) / len(records), 4),
                    "empirical_accuracy": round(sum(record[1] for record in records) / len(records), 4),
                    "samples": len(records),
                }
            )

    recent = []
    for outcome in outcomes[:20]:
        forecast = by_forecast[outcome.forecast_id]
        instrument = db.get(Instrument, forecast.instrument_id)
        recent.append(
            {
                "forecast_id": forecast.id,
                "symbol": instrument.symbol if instrument else None,
                "horizon": forecast.horizon,
                "predicted_signal": forecast.signal,
                "predicted_confidence": round((forecast.model_confidence or 0.0) * 10, 1),
                "actual_direction": outcome.realized_direction,
                "realized_return": round(outcome.realized_return or 0.0, 6),
                "correct": outcome.correct,
                "evaluated_at": outcome.evaluated_at.isoformat(),
            }
        )

    return {
        "symbol": symbol.upper() if symbol else "ALL",
        "horizon": horizon or "ALL",
        "total_predictions": len(forecast_rows),
        "scored_predictions": total,
        "pending_predictions": max(0, len(forecast_rows) - len(outcomes)),
        "correct_predictions": correct,
        "accuracy": round(accuracy, 4) if accuracy is not None else None,
        "accuracy_percent": round(accuracy * 100, 1) if accuracy is not None else None,
        "brier_score": round(sum(brier_values) / len(brier_values), 6) if brier_values else None,
        "calibration_bins": calibration_bins,
        "interval_observations": len(interval_errors),
        "interval_coverage": sum(hit for hit, _ in interval_errors) / len(interval_errors) if interval_errors else None,
        "interval_mean_width": sum(width for _, width in interval_errors) / len(interval_errors)
        if interval_errors
        else None,
        "recent_outcomes": recent,
        "learning_method": (
            "Measured realised close-to-close outcomes update rolling empirical-class calibration "
            "and are re-used as a prior for future forecasts."
        ),
        "minimum_samples_for_blend": 20,
        "learning_status": "learning" if total >= 20 else "warming_up",
    }


def _empty_learning_status(symbol: str | None, horizon: str | None) -> dict[str, Any]:
    return {
        "symbol": symbol.upper() if symbol else "ALL",
        "horizon": horizon or "ALL",
        "total_predictions": 0,
        "scored_predictions": 0,
        "pending_predictions": 0,
        "correct_predictions": 0,
        "accuracy": None,
        "accuracy_percent": None,
        "brier_score": None,
        "calibration_bins": [],
        "recent_outcomes": [],
        "learning_method": "Outcomes are retained until at least 20 scored predictions are available.",
        "minimum_samples_for_blend": 20,
        "learning_status": "warming_up",
    }


def apply_empirical_learning(
    db: Session,
    symbol: str,
    horizon: str,
    result: dict[str, Any],
) -> dict[str, Any]:
    """Blend model probabilities with a rolling empirical outcome prior."""
    status = learning_status(db, symbol=symbol, horizon=horizon)
    if status["scored_predictions"] < 20 or not result.get("probabilities"):
        result["learning"] = {**status, "blend_applied": False}
        return result

    instrument = db.scalar(select(Instrument).where(Instrument.symbol == symbol.upper()))
    if not instrument:
        return result
    forecasts = db.scalars(
        select(Forecast)
        .where(Forecast.instrument_id == instrument.id)
        .where(Forecast.horizon == horizon)
        .order_by(Forecast.created_at.desc())
    ).all()
    forecasts = [row for row in forecasts if same_mode(row.provenance)]
    outcomes = db.scalars(
        select(ForecastOutcome)
        .where(ForecastOutcome.forecast_id.in_([forecast.id for forecast in forecasts]))
        .where(ForecastOutcome.correct.is_not(None))
        .order_by(ForecastOutcome.evaluated_at.desc())
        .limit(252)
    ).all()
    by_forecast = {forecast.id: forecast for forecast in forecasts}
    counts = Counter(
        outcome.realized_direction
        for outcome in outcomes
        if outcome.realized_direction in {"down", "up", "neutral"} and by_forecast.get(outcome.forecast_id)
    )
    total = sum(counts.values())
    if total < 20:
        result["learning"] = {**status, "blend_applied": False}
        return result

    empirical = {
        "down": counts["down"] / total,
        "up": counts["up"] / total,
        "neutral": counts["neutral"] / total,
    }
    model_probs = result["probabilities"]
    blend_weight = 0.15
    adjusted = {
        "down": (1 - blend_weight) * model_probs["down"] + blend_weight * empirical["down"],
        "up": (1 - blend_weight) * model_probs["up"] + blend_weight * empirical["up"],
        "neutral": (1 - blend_weight) * model_probs["neutral"] + blend_weight * empirical["neutral"],
    }
    total_adjusted = sum(adjusted.values())
    adjusted = {key: value / total_adjusted for key, value in adjusted.items()}
    result["probabilities"] = {key: round(value, 6) for key, value in adjusted.items()}
    result["model_confidence"] = round(max(adjusted.values()), 4)
    result["confidence_score"] = round(max(adjusted.values()) * 10, 1)
    top_key = max(adjusted, key=adjusted.get)
    if not result.get("abstained"):
        result["signal"] = {
            "down": "bearish_research_signal",
            "up": "bullish_research_signal",
            "neutral": "neutral",
        }[top_key]
    result["learning"] = {
        **status,
        "blend_applied": True,
        "empirical_prior": {key: round(value, 6) for key, value in empirical.items()},
        "empirical_blend_weight": blend_weight,
        "adjustment_note": "15% of the latest rolling outcome distribution is blended with model probabilities.",
    }
    return result


def persist_prediction(db: Session, symbol: str, result: dict[str, Any]) -> Forecast | None:
    """Persist every generated forecast for later outcome scoring."""
    instrument = db.scalar(select(Instrument).where(Instrument.symbol == symbol.upper()))
    if not instrument:
        return None
    probabilities = result.get("probabilities") or {}
    expires_at = result.get("expires_at")
    try:
        expires = datetime.fromisoformat(expires_at) if expires_at else now_utc() + timedelta(days=1)
    except ValueError:
        expires = now_utc() + timedelta(days=1)
    explanation = dict(result.get("explanation") or {})
    explanation["learning"] = {
        "base_session": result.get("latest_bar_date"),
        "base_close": result.get("latest_close", result.get("price")),
        "blend_applied": (result.get("learning") or {}).get("blend_applied", False),
        "empirical_prior": (result.get("learning") or {}).get("empirical_prior"),
    }
    if not probabilities or not result.get("latest_bar_date"):
        return None
    # Repeated page views must not give the same session extra learning weight.
    previous = db.scalars(
        select(Forecast).where(
            Forecast.instrument_id == instrument.id,
            Forecast.horizon == result.get("horizon", "1d"),
            Forecast.created_at >= now_utc() - timedelta(days=10),
        )
    )
    for existing in previous:
        if (
            same_mode(existing.provenance)
            and (existing.explanation or {}).get("learning", {}).get("base_session") == result["latest_bar_date"]
        ):
            return existing
    row = Forecast(
        instrument_id=instrument.id,
        horizon=result.get("horizon", "1d"),
        signal=result.get("signal", "insufficient_confidence"),
        prob_up=probabilities.get("up"),
        prob_down=probabilities.get("down"),
        prob_neutral=probabilities.get("neutral"),
        expected_return=result.get("expected_return"),
        return_low=(result.get("prediction_interval_90pct") or [None, None])[0],
        return_high=(result.get("prediction_interval_90pct") or [None, None])[1],
        expected_vol=result.get("expected_volatility"),
        downside_risk=result.get("downside_risk"),
        scenarios=result.get("scenarios") or {},
        model_confidence=result.get("model_confidence") or 0.0,
        data_quality_score=result.get("data_quality_score") or 0.0,
        abstained=result.get("abstained_before_learning", result.get("abstained", True)),
        abstain_reasons=result.get("abstain_reasons") or [],
        explanation=explanation,
        invalidation_conditions=result.get("invalidation_conditions") or [],
        probability_definition=result.get("probability_definition", ""),
        disclaimer=result.get("disclaimer", ""),
        created_at=now_utc(),
        expires_at=expires,
        provenance={**(result.get("provenance") or {}), "collection_mode": settings.data_mode.value},
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
