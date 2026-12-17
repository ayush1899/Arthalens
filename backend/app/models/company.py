"""Company profiles, financials, corporate actions and exchange filings.

Each fundamental metric records a ``metric_basis`` so the UI can state whether a
value is reported, calculated, estimated, adjusted or unavailable.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Date,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UTCDateTime

# metric_basis values
BASIS_REPORTED = "reported"
BASIS_CALCULATED = "calculated"
BASIS_ESTIMATED = "estimated"
BASIS_ADJUSTED = "adjusted"
BASIS_UNAVAILABLE = "unavailable"


class CompanyProfile(Base, TimestampMixin):
    __tablename__ = "company_profiles"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), unique=True, nullable=False)
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    sector: Mapped[str] = mapped_column(String(80), default="")
    industry: Mapped[str] = mapped_column(String(120), default="")
    website: Mapped[str] = mapped_column(String(300), default="")
    ir_page_url: Mapped[str] = mapped_column(String(300), default="")
    market_cap: Mapped[float | None] = mapped_column(Numeric(22, 2), nullable=True)
    market_cap_basis: Mapped[str] = mapped_column(String(16), default=BASIS_CALCULATED)
    # key ratios with per-metric basis
    ratios: Mapped[dict] = mapped_column(JSON, default=dict)  # {pe:{value,basis}, pb:{...}, ...}
    shareholding: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)


class CompanyFinancial(Base, TimestampMixin):
    """One row per reporting period (quarter/year)."""

    __tablename__ = "company_financials"
    __table_args__ = (
        UniqueConstraint(
            "instrument_id",
            "period_type",
            "period_end",
            name="uq_company_financials_instrument_id_period_type_period_end",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), nullable=False)
    period_type: Mapped[str] = mapped_column(String(8), nullable=False)  # Q|FY
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    reported_at: Mapped[date | None] = mapped_column(Date, nullable=True)  # point-in-time guard
    revenue: Mapped[float | None] = mapped_column(Numeric(22, 2), nullable=True)
    net_profit: Mapped[float | None] = mapped_column(Numeric(22, 2), nullable=True)
    ebitda: Mapped[float | None] = mapped_column(Numeric(22, 2), nullable=True)
    eps: Mapped[float | None] = mapped_column(Numeric(14, 4), nullable=True)
    total_debt: Mapped[float | None] = mapped_column(Numeric(22, 2), nullable=True)
    operating_cash_flow: Mapped[float | None] = mapped_column(Numeric(22, 2), nullable=True)
    metrics_basis: Mapped[dict] = mapped_column(JSON, default=dict)
    is_restated: Mapped[bool] = mapped_column(default=False)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)


class CorporateAction(Base, TimestampMixin):
    __tablename__ = "corporate_actions"
    __table_args__ = (Index("ix_corporate_actions_instrument_exdate", "instrument_id", "ex_date"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), nullable=False)
    action_type: Mapped[str] = mapped_column(String(24), nullable=False)  # dividend|split|bonus|...
    ex_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    record_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    ratio_from: Mapped[float | None] = mapped_column(Numeric(14, 4), nullable=True)
    ratio_to: Mapped[float | None] = mapped_column(Numeric(14, 4), nullable=True)
    amount: Mapped[float | None] = mapped_column(Numeric(14, 4), nullable=True)
    description: Mapped[str] = mapped_column(String(300), default="")
    source_url: Mapped[str] = mapped_column(String(500), default="")
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)


class CorporateFiling(Base, TimestampMixin):
    __tablename__ = "corporate_filings"
    __table_args__ = (
        Index("ix_corporate_filings_instrument_filed", "instrument_id", "filed_at"),
        UniqueConstraint("source", "external_id", name="uq_corporate_filings_source_external_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), nullable=False)
    filing_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    filed_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)  # NSE|BSE|SEBI|MCA
    external_id: Mapped[str] = mapped_column(String(120), nullable=False)
    document_url: Mapped[str] = mapped_column(String(600), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False)
