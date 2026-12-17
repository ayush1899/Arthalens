"""Portfolios, transactions, watchlists and alerts. All scoped per user."""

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
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, UUIDPkMixin

TXN_BUY = "buy"
TXN_SELL = "sell"
TXN_DIVIDEND = "dividend"
TXN_SPLIT = "split"
TXN_BONUS = "bonus"


class Portfolio(Base, UUIDPkMixin, TimestampMixin):
    __tablename__ = "portfolios"
    __table_args__ = (Index("ix_portfolios_user", "user_id"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    base_currency: Mapped[str] = mapped_column(String(3), default="INR")
    benchmark: Mapped[str] = mapped_column(String(32), default="NIFTY50")
    notes: Mapped[str] = mapped_column(Text, default="")

    transactions: Mapped[list[PortfolioTransaction]] = relationship(
        back_populates="portfolio", cascade="all, delete-orphan"
    )


class PortfolioTransaction(Base, TimestampMixin):
    __tablename__ = "portfolio_transactions"
    __table_args__ = (Index("ix_portfolio_transactions_portfolio_date", "portfolio_id", "trade_date"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    portfolio_id: Mapped[str] = mapped_column(ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False)
    instrument_id: Mapped[int | None] = mapped_column(ForeignKey("instruments.id"), nullable=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    exchange: Mapped[str] = mapped_column(String(16), default="NSE")
    txn_type: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(20, 4), default=0)
    price: Mapped[float] = mapped_column(Numeric(18, 4), default=0)
    fees: Mapped[float] = mapped_column(Numeric(14, 4), default=0)
    ratio_from: Mapped[float | None] = mapped_column(Numeric(14, 4), nullable=True)
    ratio_to: Mapped[float | None] = mapped_column(Numeric(14, 4), nullable=True)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str] = mapped_column(String(300), default="")

    portfolio: Mapped[Portfolio] = relationship(back_populates="transactions")


class Watchlist(Base, UUIDPkMixin, TimestampMixin):
    __tablename__ = "watchlists"
    __table_args__ = (Index("ix_watchlists_user", "user_id"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    items: Mapped[list[WatchlistItem]] = relationship(back_populates="watchlist", cascade="all, delete-orphan")


class WatchlistItem(Base, TimestampMixin):
    __tablename__ = "watchlist_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    watchlist_id: Mapped[str] = mapped_column(ForeignKey("watchlists.id", ondelete="CASCADE"), nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    exchange: Mapped[str] = mapped_column(String(16), default="NSE")
    sort_order: Mapped[int] = mapped_column(default=0)

    watchlist: Mapped[Watchlist] = relationship(back_populates="items")


class Alert(Base, UUIDPkMixin, TimestampMixin):
    __tablename__ = "alerts"
    __table_args__ = (Index("ix_alerts_user_active", "user_id", "is_active"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    alert_type: Mapped[str] = mapped_column(String(24), nullable=False)  # price|volume|filing|news|risk
    symbol: Mapped[str] = mapped_column(String(32), default="")
    exchange: Mapped[str] = mapped_column(String(16), default="NSE")
    condition: Mapped[dict] = mapped_column(JSON, default=dict)  # {op:">", field:"last_price", value:...}
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    trigger_count: Mapped[int] = mapped_column(default=0)
    delivery: Mapped[str] = mapped_column(String(24), default="in_app")
