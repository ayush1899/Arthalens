"""Fixed-deposit products and rate history.

Ranking must never be by headline rate alone, so safety-relevant attributes
(institution type, insurance, lock-in, penalty) are first-class columns."""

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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime


class FDProduct(Base, TimestampMixin):
    __tablename__ = "fd_products"
    __table_args__ = (
        UniqueConstraint(
            "bank_name",
            "tenure_days",
            "effective_date",
            name="uq_fd_products_bank_name_tenure_days_effective_date",
        ),
        Index("ix_fd_products_bank", "bank_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    bank_name: Mapped[str] = mapped_column(String(160), nullable=False)
    bank_category: Mapped[str] = mapped_column(String(40), nullable=False)  # PSU|private|SFB|coop|NBFC
    tenure_days: Mapped[int] = mapped_column(nullable=False)
    tenure_label: Mapped[str] = mapped_column(String(48), default="")
    general_rate: Mapped[float] = mapped_column(Numeric(6, 3), nullable=False)
    senior_rate: Mapped[float | None] = mapped_column(Numeric(6, 3), nullable=True)
    min_deposit: Mapped[float] = mapped_column(Numeric(16, 2), default=0)
    max_deposit: Mapped[float | None] = mapped_column(Numeric(16, 2), nullable=True)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    premature_withdrawal: Mapped[str] = mapped_column(Text, default="")
    payout_frequency: Mapped[str] = mapped_column(String(24), default="cumulative")
    compounding: Mapped[str] = mapped_column(String(24), default="quarterly")
    dicgc_insured: Mapped[bool] = mapped_column(Boolean, default=True)
    insurance_note: Mapped[str] = mapped_column(String(300), default="")
    special_conditions: Mapped[str] = mapped_column(Text, default="")
    source_url: Mapped[str] = mapped_column(String(500), default="")
    last_verified_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)

    history: Mapped[list[FDRateHistory]] = relationship(back_populates="product", cascade="all, delete-orphan")


class FDRateHistory(Base):
    __tablename__ = "fd_rate_history"
    __table_args__ = (Index("ix_fd_rate_history_product_date", "product_id", "effective_date"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("fd_products.id", ondelete="CASCADE"), nullable=False)
    general_rate: Mapped[float] = mapped_column(Numeric(6, 3), nullable=False)
    senior_rate: Mapped[float | None] = mapped_column(Numeric(6, 3), nullable=True)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    source_url: Mapped[str] = mapped_column(String(500), default="")

    product: Mapped[FDProduct] = relationship(back_populates="history")
