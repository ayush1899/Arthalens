"""Data provenance primitives.

Every value a provider returns is wrapped in a :class:`Provenance` envelope so
the UI can always answer: where did this come from, how fresh is it, is it live
or demo, and can we trust it? This is the mechanism that makes it *impossible*
to present demo/delayed/synthetic data as live.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.core.indian import now_utc


class DataClass(StrEnum):
    REAL_TIME = "real_time"
    DELAYED = "delayed"
    END_OF_DAY = "end_of_day"


class LicenceClass(StrEnum):
    LICENSED = "licensed"  # held commercial/exchange licence
    PERMITTED_DELAYED = "permitted_delayed"
    PUBLIC_DOMAIN = "public_domain"
    FIXTURE = "fixture"  # deterministic test/demo data
    UNKNOWN = "unknown"


class DataQuality(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    STALE = "stale"
    MISSING = "missing"
    CONFLICTING = "conflicting"


class ValidationResult(StrEnum):
    PASSED = "passed"
    WARNING = "warning"
    FAILED = "failed"
    NOT_RUN = "not_run"


class ProviderMode(StrEnum):
    DEMO = "DEMO"
    DELAYED = "DELAYED"
    LIVE = "LIVE"


class Provenance(BaseModel):
    """Full provenance for a single datum or batch of data."""

    provider_name: str
    mode: ProviderMode = ProviderMode.DEMO
    source_url: str | None = None
    exchange_or_institution: str | None = None

    retrieved_at: datetime = Field(default_factory=now_utc)
    market_timestamp: datetime | None = None

    data_class: DataClass = DataClass.END_OF_DAY
    delay_seconds: int | None = None

    licence: LicenceClass = LicenceClass.FIXTURE
    quality: DataQuality = DataQuality.OK
    validation: ValidationResult = ValidationResult.NOT_RUN

    last_successful_update: datetime | None = None
    is_stale: bool = False
    staleness_reason: str | None = None

    raw_record_id: str | None = None

    # Human-readable, UI-facing label. Never the word "live" unless mode is LIVE.
    @property
    def display_label(self) -> str:
        if self.mode == ProviderMode.LIVE:
            base = "LIVE"
        elif self.mode == ProviderMode.DELAYED:
            base = (f"DELAYED ~{self.delay_seconds // 60}m" if self.delay_seconds is not None
                    else "DELAYED · lag unspecified")
        else:
            base = "DEMO (sample data)"
        if self.is_stale:
            base += " · STALE"
        return base

    def mark_stale(self, reason: str) -> Provenance:
        self.is_stale = True
        self.staleness_reason = reason
        if self.quality == DataQuality.OK:
            self.quality = DataQuality.STALE
        return self


class Provenanced[T](BaseModel):
    """Generic container pairing a payload with its provenance."""

    data: T
    provenance: Provenance
