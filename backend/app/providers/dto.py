"""Normalized internal DTOs returned by every provider.

Providers must map vendor-specific payloads to these models so business logic
never depends on a vendor's wire format. Each DTO carries a :class:`Provenance`.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.core.provenance import Provenance


class QuoteDTO(BaseModel):
    symbol: str
    exchange: str = "NSE"
    name: str = ""
    last_price: float
    change: float = 0.0
    change_pct: float = 0.0
    open: float | None = None
    high: float | None = None
    low: float | None = None
    prev_close: float | None = None
    volume: int | None = None
    week52_high: float | None = None
    week52_low: float | None = None
    market_ts: datetime
    provenance: Provenance


class IndexDTO(BaseModel):
    code: str
    name: str
    value: float
    change: float = 0.0
    change_pct: float = 0.0
    open: float | None = None
    high: float | None = None
    low: float | None = None
    prev_close: float | None = None
    advances: int | None = None
    declines: int | None = None
    unchanged: int | None = None
    market_ts: datetime
    provenance: Provenance


class BarDTO(BaseModel):
    bar_date: date
    open: float
    high: float
    low: float
    close: float
    adj_close: float
    volume: int = 0


class BarSeriesDTO(BaseModel):
    symbol: str
    exchange: str = "NSE"
    interval: str = "1d"
    bars: list[BarDTO]
    provenance: Provenance


class MarketStatusDTO(BaseModel):
    exchange: str = "NSE"
    state: str  # pre_open|open|closed|special
    session_label: str = ""
    next_session_at: datetime | None = None
    as_of: datetime
    provenance: Provenance


class BreadthDTO(BaseModel):
    advances: int
    declines: int
    unchanged: int
    advance_decline_ratio: float
    new_highs_52w: int = 0
    new_lows_52w: int = 0
    provenance: Provenance


class FilingDTO(BaseModel):
    symbol: str
    exchange: str = "NSE"
    filing_type: str
    title: str
    filed_at: datetime
    source: str
    external_id: str
    document_url: str = ""
    summary: str = ""
    provenance: Provenance


class CorporateActionDTO(BaseModel):
    symbol: str
    exchange: str = "NSE"
    action_type: str
    ex_date: date | None = None
    record_date: date | None = None
    ratio_from: float | None = None
    ratio_to: float | None = None
    amount: float | None = None
    description: str = ""
    source_url: str = ""
    provenance: Provenance


class NewsDTO(BaseModel):
    headline: str
    neutral_summary: str = ""
    publisher: str
    publisher_domain: str = ""
    publisher_tier: int = 3
    author: str | None = None
    url: str
    published_at: datetime
    retrieved_at: datetime
    event_category: str = "general"
    symbols: list[str] = Field(default_factory=list)
    companies: list[str] = Field(default_factory=list)
    sectors: list[str] = Field(default_factory=list)
    supporting_documents: list[dict] = Field(default_factory=list)
    contradicting_documents: list[dict] = Field(default_factory=list)
    provenance: Provenance


class GoldPriceDTO(BaseModel):
    metal: str = "gold"
    price_kind: str  # benchmark|futures|indicative_retail|jeweller
    purity: str = "24K"
    city: str | None = None
    price_per_gram: float
    price_per_10g: float
    currency: str = "INR"
    includes_tax: bool = False
    tax_note: str = ""
    market_ts: datetime
    provenance: Provenance


class FDProductDTO(BaseModel):
    bank_name: str
    bank_category: str
    tenure_days: int
    tenure_label: str = ""
    general_rate: float
    senior_rate: float | None = None
    min_deposit: float = 0.0
    max_deposit: float | None = None
    effective_date: date
    premature_withdrawal: str = ""
    payout_frequency: str = "cumulative"
    compounding: str = "quarterly"
    dicgc_insured: bool = True
    insurance_note: str = ""
    special_conditions: str = ""
    source_url: str = ""
    last_verified_at: datetime
    provenance: Provenance


class MacroIndicatorDTO(BaseModel):
    code: str  # repo_rate|crr|cpi_yoy|wpi_yoy|gdp_growth|usd_inr
    name: str
    value: float
    unit: str = "%"
    as_of: date
    source: str = ""
    source_url: str = ""
    provenance: Provenance


class NotificationDTO(BaseModel):
    channel: str = "in_app"
    recipient: str
    subject: str
    body: str
    meta: dict = Field(default_factory=dict)
