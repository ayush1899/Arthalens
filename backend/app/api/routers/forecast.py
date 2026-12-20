"""Forecast Lab: probabilistic forecasts, explanations and backtests."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_analyst
from app.core.indian import now_utc
from app.ml import backtest as bt
from app.ml.features import build_features
from app.models.forecast import Forecast, ModelDefinition
from app.models.user import User
from app.providers.registry import get_registry
from app.services import catalog, daily_report_service, forecast_service, learning_service, ollama_service

router = APIRouter()


@router.get("/ai-status")
def ai_status(
    user: User = Depends(get_current_user),
) -> dict:
    return ollama_service.ollama_service.health()


@router.post("/ai-brief")
def ai_brief(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    report = daily_report_service.get_or_create_daily_report(db)
    learning = learning_service.learning_status(db)
    return ollama_service.ollama_service.generate_market_brief(report, learning)


@router.post("/evaluate-outcomes")
def evaluate_outcomes(
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
) -> dict:
    return learning_service.evaluate_expired_forecasts(db)


@router.get("/learning-status")
def learning_status(
    symbol: str | None = None,
    horizon: str | None = Query(default=None, pattern="^(1d|5d|20d)$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    learning_service.evaluate_expired_forecasts(db)
    return learning_service.learning_status(db, symbol=symbol, horizon=horizon)


@router.get("/daily-report")
def daily_report(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    learning_service.evaluate_expired_forecasts(db)
    return daily_report_service.get_or_create_daily_report(db)


@router.get("/models")
def models(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    out = []
    for d in db.scalars(select(ModelDefinition)):
        versions = [
            {
                "version": v.version,
                "algorithm": v.algorithm,
                "status": v.status,
                "beats_baseline": v.beats_baseline,
                "approved_by": v.approved_by,
            }
            for v in d.versions
        ]
        out.append({"key": d.key, "name": d.name, "task": d.task, "horizon": d.horizon, "versions": versions})
    return out


@router.get("/{symbol}")
def forecast(
    symbol: str,
    horizon: str = Query(default="1d", pattern="^(1d|5d|20d)$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    result = forecast_service.generate_forecast(symbol, horizon)
    learning_service.evaluate_expired_forecasts(db)
    learning_service.apply_empirical_learning(db, symbol, horizon, result)
    result["learning_status"] = learning_service.learning_status(db, symbol=symbol, horizon=horizon)
    learning_service.persist_prediction(db, symbol, result)
    return result


def _persist(db: Session, symbol: str, result: dict) -> None:
    instrument = catalog.get_instrument(db, symbol)
    if not instrument:
        return
    probs = result.get("probabilities") or {}
    row = Forecast(
        instrument_id=instrument.id,
        horizon=result["horizon"],
        signal=result["signal"],
        prob_up=probs.get("up"),
        prob_down=probs.get("down"),
        prob_neutral=probs.get("neutral"),
        expected_return=result.get("expected_return"),
        return_low=(result.get("prediction_interval_90pct") or [None, None])[0],
        return_high=(result.get("prediction_interval_90pct") or [None, None])[1],
        expected_vol=result.get("expected_volatility"),
        downside_risk=result.get("downside_risk"),
        scenarios=result.get("scenarios") or {},
        model_confidence=result.get("model_confidence") or 0.0,
        data_quality_score=result.get("data_quality_score") or 0.0,
        abstained=result.get("abstained", True),
        abstain_reasons=result.get("abstain_reasons") or [],
        explanation=result.get("explanation") or {},
        invalidation_conditions=result.get("invalidation_conditions") or [],
        probability_definition=result.get("probability_definition", ""),
        disclaimer=result.get("disclaimer", ""),
        created_at=now_utc(),
        expires_at=datetime.fromisoformat(result["expires_at"]),
        provenance=result.get("provenance") or {},
    )
    db.add(row)
    db.commit()


@router.post("/{symbol}/backtest")
def backtest_endpoint(
    symbol: str,
    horizon: str = Query(default="1d", pattern="^(1d|5d|20d)$"),
    seed: int = Query(default=42),
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
) -> dict:
    cfg = forecast_service.HORIZONS[horizon]
    series = get_registry().historical.get_bars(symbol, end=date.today())
    if not series:
        return {"status": "no_data"}
    fm = build_features([b.model_dump() for b in series.bars])
    result = bt.walk_forward(fm, horizon=cfg["steps"], neutral_band=cfg["neutral_band"], seed=seed)
    result["config_hash"] = bt.config_hash(
        {"symbol": symbol.upper(), "horizon": horizon, "seed": seed, "band": cfg["neutral_band"]}
    )
    result["beats_baselines"] = bt.beats_baselines(result)
    result["reproducible"] = True
    return result
