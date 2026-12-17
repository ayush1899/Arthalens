"""Portfolio, watchlist and alert request/response schemas."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class PortfolioCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    benchmark: str = "NIFTY50"
    notes: str = ""


class TransactionCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"
    txn_type: str = Field(pattern="^(buy|sell|dividend|split|bonus)$")
    quantity: float = Field(ge=0)
    price: float = Field(ge=0)
    fees: float = Field(default=0, ge=0)
    ratio_from: float | None = None
    ratio_to: float | None = None
    trade_date: date
    notes: str = ""


class WatchlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class WatchlistItemCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"


class AlertCreate(BaseModel):
    alert_type: str = Field(pattern="^(price|volume|filing|news|risk)$")
    symbol: str = ""
    exchange: str = "NSE"
    condition: dict = Field(default_factory=dict)
    delivery: str = "in_app"
