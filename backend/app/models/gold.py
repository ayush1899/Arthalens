"""Precious-metals pricing.

``price_kind`` distinguishes benchmark / futures / indicative_retail / jeweller so
the UI never conflates them, and city prices are only ever stored when a real
provider supplies them (never invented)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UTCDateTime

KIND_BENCHMARK = "benchmark"
KIND_FUTURES = "futures"
KIND_RETAIL = "indicative_retail"
KIND_JEWELLER = "jeweller"


class GoldPrice(Base, TimestampMixin):
    __tablename__ = "gold_prices"
    __table_args__ = (Index("ix_gold_prices_metal_kind_ts", "metal", "price_kind", "market_ts"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    metal: Mapped[str] = mapped_column(String(8), default="gold")  # gold|silver
    price_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    purity: Mapped[str] = mapped_column(String(8), default="24K")  # 24K|22K
    city: Mapped[str | None] = mapped_column(String(48), nullable=True)
    price_per_gram: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    price_per_10g: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    includes_tax: Mapped[bool] = mapped_column(default=False)
    tax_note: Mapped[str] = mapped_column(String(200), default="")
    market_ts: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)
