"""Paper-trading accounts, orders and fills (no real-money execution)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, UUIDPkMixin


class PaperAccount(Base, UUIDPkMixin, TimestampMixin):
    __tablename__ = "paper_accounts"
    __table_args__ = (Index("ix_paper_accounts_user", "user_id"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), default="Paper Account")
    starting_cash: Mapped[float] = mapped_column(Numeric(18, 2), default=1000000)
    cash_balance: Mapped[float] = mapped_column(Numeric(18, 2), default=1000000)
    currency: Mapped[str] = mapped_column(String(3), default="INR")

    orders: Mapped[list[PaperOrder]] = relationship(back_populates="account", cascade="all, delete-orphan")


class PaperOrder(Base, UUIDPkMixin, TimestampMixin):
    __tablename__ = "paper_orders"
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "idempotency_key",
            name="uq_paper_orders_account_id_idempotency_key",
        ),
        Index("ix_paper_orders_account_created", "account_id", "created_at"),
    )

    account_id: Mapped[str] = mapped_column(ForeignKey("paper_accounts.id", ondelete="CASCADE"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    exchange: Mapped[str] = mapped_column(String(16), default="NSE")
    side: Mapped[str] = mapped_column(String(4), nullable=False)  # buy|sell
    order_type: Mapped[str] = mapped_column(String(8), nullable=False)  # market|limit
    quantity: Mapped[float] = mapped_column(Numeric(20, 4), nullable=False)
    limit_price: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|filled|partial|rejected|cancelled
    filled_qty: Mapped[float] = mapped_column(Numeric(20, 4), default=0)
    avg_fill_price: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    charges: Mapped[dict] = mapped_column(JSON, default=dict)  # brokerage/STT/GST breakdown
    total_charges: Mapped[float] = mapped_column(Numeric(14, 4), default=0)
    reject_reason: Mapped[str] = mapped_column(String(200), default="")
    journal_note: Mapped[str] = mapped_column(Text, default="")

    account: Mapped[PaperAccount] = relationship(back_populates="orders")
    fills: Mapped[list[PaperFill]] = relationship(back_populates="order", cascade="all, delete-orphan")


class PaperFill(Base):
    __tablename__ = "paper_fills"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("paper_orders.id", ondelete="CASCADE"), index=True, nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(20, 4), nullable=False)
    price: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False)
    slippage: Mapped[float] = mapped_column(Numeric(18, 4), default=0)
    filled_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    order: Mapped[PaperOrder] = relationship(back_populates="fills")
