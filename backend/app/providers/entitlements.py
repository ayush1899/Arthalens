"""Match a locally reviewed market-data agreement to its actual scope.

The application cannot infer training permission from a successful market-data login.
No licence is bundled or granted by this module.
"""

import json
import os
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.indian import now_ist


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agreement_ref: str = Field(min_length=3, max_length=180)
    provider: str
    symbols: list[str] = Field(min_length=1)
    history_start: date
    history_end: date
    expires: date
    model_training: bool

    @model_validator(mode="after")
    def check_dates(self):
        if self.history_end < self.history_start:
            raise ValueError("Invalid licence period")
        return self


def agreement(provider, symbol, start, end):
    file = os.environ.get("BMA_DATA_ENTITLEMENTS")
    if not file or provider not in {
        "upstox-market-data",
        "NSE-local-csv",
        "BSE-local-csv",
        "tejhq-NSE",
        "tejhq-BSE",
        "dhan-historical-NSE",
        "dhan-historical-BSE",
    }:
        return None
    try:
        grants = [Grant.model_validate(x) for x in json.loads(Path(file).read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        return None
    for grant in grants:
        if (
            provider == grant.provider
            and symbol.upper() in grant.symbols
            and grant.model_training
            and grant.expires >= now_ist().date()
            and grant.history_start <= start <= end <= grant.history_end
        ):
            return grant.agreement_ref
    return None
