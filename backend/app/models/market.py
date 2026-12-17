"""Exchanges, instruments, symbol mappings, quotes, bars, indices, calendar."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime

MONEY = Numeric(18, 4)
QTY = Numeric(20, 4)


class Exchange(Base, TimestampMixin):
    __tablename__ = "exchanges"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)  # NSE, BSE
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    timezone: Mapped[str] = mapped_column(String(32), default="Asia/Kolkata")
    country: Mapped[str] = mapped_column(String(2), default="IN")

    instruments: Mapped[list[Instrument]] = relationship(back_populates="exchange")


class Instrument(Base, TimestampMixin):
    __tablename__ = "instruments"
    __table_args__ = (
        UniqueConstraint("exchange_id", "symbol", name="uq_instruments_exchange_id_symbol"),
        Index("ix_instruments_isin", "isin"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    exchange_id: Mapped[int] = mapped_column(ForeignKey("exchanges.id"), nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    isin: Mapped[str | None] = mapped_column(String(12), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    instrument_type: Mapped[str] = mapped_column(String(16), default="EQUITY")  # EQUITY|INDEX|FUT|OPT
    sector: Mapped[str] = mapped_column(String(80), default="")
    industry: Mapped[str] = mapped_column(String(120), default="")
    lot_size: Mapped[int] = mapped_column(default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_fno: Mapped[bool] = mapped_column(Boolean, default=False)

    exchange: Mapped[Exchange] = relationship(back_populates="instruments")


class SymbolMapping(Base, TimestampMixin):
    """Maps a canonical instrument to vendor/exchange-specific symbols."""

    __tablename__ = "symbol_mappings"
    __table_args__ = (
        UniqueConstraint("namespace", "external_symbol", name="uq_symbol_mappings_namespace_external_symbol"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), nullable=False)
    namespace: Mapped[str] = mapped_column(String(32), nullable=False)  # NSE|BSE|BROKER|ISIN
    external_symbol: Mapped[str] = mapped_column(String(64), nullable=False)
    external_token: Mapped[str] = mapped_column(String(64), default="")


class MarketQuote(Base):
    """Latest snapshot quote per instrument (demo/delayed/live per provenance)."""

    __tablename__ = "market_quotes"
    __table_args__ = (Index("ix_market_quotes_instrument_ts", "instrument_id", "market_ts"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), nullable=False)
    last_price: Mapped[float] = mapped_column(MONEY, nullable=False)
    change: Mapped[float] = mapped_column(MONEY, default=0)
    change_pct: Mapped[float] = mapped_column(Numeric(10, 4), default=0)
    open: Mapped[float | None] = mapped_column(MONEY, nullable=True)
    high: Mapped[float | None] = mapped_column(MONEY, nullable=True)
    low: Mapped[float | None] = mapped_column(MONEY, nullable=True)
    prev_close: Mapped[float | None] = mapped_column(MONEY, nullable=True)
    volume: Mapped[int | None] = mapped_column(Numeric(20, 0), nullable=True)
    week52_high: Mapped[float | None] = mapped_column(MONEY, nullable=True)
    week52_low: Mapped[float | None] = mapped_column(MONEY, nullable=True)
    market_ts: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)


class HistoricalBar(Base):
    """Corporate-action-adjusted OHLCV bars. Partition by (instrument, interval) in prod."""

    __tablename__ = "historical_bars"
    __table_args__ = (
        UniqueConstraint(
            "instrument_id",
            "interval",
            "bar_date",
            name="uq_historical_bars_instrument_id_interval_bar_date",
        ),
        Index("ix_historical_bars_instrument_date", "instrument_id", "bar_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), nullable=False)
    interval: Mapped[str] = mapped_column(String(8), default="1d")  # 1d, 1w, etc.
    bar_date: Mapped[date] = mapped_column(Date, nullable=False)
    open: Mapped[float] = mapped_column(MONEY, nullable=False)
    high: Mapped[float] = mapped_column(MONEY, nullable=False)
    low: Mapped[float] = mapped_column(MONEY, nullable=False)
    close: Mapped[float] = mapped_column(MONEY, nullable=False)
    adj_close: Mapped[float] = mapped_column(MONEY, nullable=False)
    volume: Mapped[int] = mapped_column(Numeric(20, 0), default=0)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)


class IndexValue(Base):
    __tablename__ = "index_values"
    __table_args__ = (Index("ix_index_values_code_ts", "index_code", "market_ts"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    index_code: Mapped[str] = mapped_column(String(32), nullable=False)  # NIFTY50, SENSEX...
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    value: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False)
    change: Mapped[float] = mapped_column(Numeric(18, 4), default=0)
    change_pct: Mapped[float] = mapped_column(Numeric(10, 4), default=0)
    open: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    high: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    low: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    prev_close: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    advances: Mapped[int | None] = mapped_column(nullable=True)
    declines: Mapped[int | None] = mapped_column(nullable=True)
    unchanged: Mapped[int | None] = mapped_column(nullable=True)
    market_ts: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)


class MarketCalendar(Base, TimestampMixin):
    """Configurable trading calendar (no hard-coded holidays). Admin-managed."""

    __tablename__ = "market_calendar"
    __table_args__ = (
        UniqueConstraint("exchange_code", "session_date", name="uq_market_calendar_exchange_code_session_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    exchange_code: Mapped[str] = mapped_column(String(16), nullable=False)
    session_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_trading_day: Mapped[bool] = mapped_column(Boolean, default=True)
    session_type: Mapped[str] = mapped_column(String(24), default="normal")  # normal|special|muhurat
    open_time: Mapped[str] = mapped_column(String(8), default="09:15")
    close_time: Mapped[str] = mapped_column(String(8), default="15:30")
    description: Mapped[str] = mapped_column(String(200), default="")
    source_url: Mapped[str] = mapped_column(String(500), default="")
