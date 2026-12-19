"""Model registry, forecasts, outcomes, backtests and metrics.

Forecasts store precise probability definitions, calibration evidence and
invalidation conditions so nothing is ever presented as a guaranteed outcome."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime

SIGNAL_BULLISH = "bullish_research_signal"
SIGNAL_NEUTRAL = "neutral"
SIGNAL_BEARISH = "bearish_research_signal"
SIGNAL_ABSTAIN = "insufficient_confidence"


class ModelDefinition(Base, TimestampMixin):
    __tablename__ = "model_definitions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    task: Mapped[str] = mapped_column(String(32), default="direction")  # direction|return|vol
    horizon: Mapped[str] = mapped_column(String(16), default="1d")  # 1d|5d|20d
    description: Mapped[str] = mapped_column(Text, default="")

    versions: Mapped[list[ModelVersion]] = relationship(back_populates="definition", cascade="all, delete-orphan")


class ModelVersion(Base, TimestampMixin):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("definition_id", "version", name="uq_model_versions_definition_id_version"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    definition_id: Mapped[int] = mapped_column(ForeignKey("model_definitions.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), default="logistic_regression")
    status: Mapped[str] = mapped_column(String(16), default="candidate")  # candidate|approved|retired
    approved_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    beats_baseline: Mapped[bool] = mapped_column(Boolean, default=False)
    artifact_path: Mapped[str] = mapped_column(String(300), default="")
    feature_list: Mapped[list] = mapped_column(JSON, default=list)
    training_window: Mapped[dict] = mapped_column(JSON, default=dict)
    hyperparams: Mapped[dict] = mapped_column(JSON, default=dict)
    card: Mapped[dict] = mapped_column(JSON, default=dict)  # model-card snapshot

    definition: Mapped[ModelDefinition] = relationship(back_populates="versions")
    metrics: Mapped[list[ModelMetric]] = relationship(back_populates="model_version", cascade="all, delete-orphan")


class Forecast(Base):
    __tablename__ = "forecasts"
    __table_args__ = (
        Index("ix_forecasts_instrument_created", "instrument_id", "created_at"),
        Index("ix_forecasts_horizon", "horizon"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), nullable=False)
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id"), nullable=True)
    horizon: Mapped[str] = mapped_column(String(16), nullable=False)
    signal: Mapped[str] = mapped_column(String(32), default=SIGNAL_ABSTAIN)

    prob_up: Mapped[float | None] = mapped_column(Float, nullable=True)
    prob_down: Mapped[float | None] = mapped_column(Float, nullable=True)
    prob_neutral: Mapped[float | None] = mapped_column(Float, nullable=True)
    expected_return: Mapped[float | None] = mapped_column(Float, nullable=True)
    return_low: Mapped[float | None] = mapped_column(Float, nullable=True)  # prediction interval
    return_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    expected_vol: Mapped[float | None] = mapped_column(Float, nullable=True)
    downside_risk: Mapped[float | None] = mapped_column(Float, nullable=True)

    scenarios: Mapped[dict] = mapped_column(JSON, default=dict)  # bull/base/bear
    model_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    data_quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    abstained: Mapped[bool] = mapped_column(Boolean, default=True)
    abstain_reasons: Mapped[list] = mapped_column(JSON, default=list)

    explanation: Mapped[dict] = mapped_column(JSON, default=dict)  # factors, features, SHAP-like
    invalidation_conditions: Mapped[list] = mapped_column(JSON, default=list)
    probability_definition: Mapped[str] = mapped_column(Text, default="")
    disclaimer: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)


class DailyMarketReportSnapshot(Base):
    __tablename__ = "daily_market_report_snapshots"
    __table_args__ = (
        UniqueConstraint("report_date", "data_mode", name="uq_daily_market_report_date_mode"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    report_date: Mapped[date] = mapped_column(Date, nullable=False)
    data_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)


class ForecastOutcome(Base):
    """Realised outcome for a past forecast (for calibration / honesty)."""

    __tablename__ = "forecast_outcomes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    forecast_id: Mapped[int] = mapped_column(
        ForeignKey("forecasts.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    realized_return: Mapped[float | None] = mapped_column(Float, nullable=True)
    realized_direction: Mapped[str | None] = mapped_column(String(8), nullable=True)
    correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)


class BacktestRun(Base):
    __tablename__ = "backtest_runs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id"), nullable=True)
    config_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    seed: Mapped[int] = mapped_column(default=42)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    results: Mapped[dict] = mapped_column(JSON, default=dict)
    baselines: Mapped[dict] = mapped_column(JSON, default=dict)
    reproducible: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)


class ModelMetric(Base):
    __tablename__ = "model_metrics"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    model_version_id: Mapped[int] = mapped_column(
        ForeignKey("model_versions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    split: Mapped[str] = mapped_column(String(16), default="test")  # train|val|test|oos
    metric_name: Mapped[str] = mapped_column(String(48), nullable=False)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    regime: Mapped[str] = mapped_column(String(24), default="all")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    model_version: Mapped[ModelVersion] = relationship(back_populates="metrics")
