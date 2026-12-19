"""App metadata: product name, data mode, disclaimers, provider health, flags.

The frontend reads ``/api/meta`` on load to render the global data-mode badge and
disclaimers. This is how DEMO/DELAYED/LIVE can never be confused.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core import disclaimers
from app.core.config import settings
from app.models.user import FeatureFlag
from app.providers.registry import get_registry

router = APIRouter()

DEFAULT_FLAGS = {
    "personalized_advice": False,  # stays off until compliance approval
    "real_broker_execution": False,
    "intraday_forecasts": False,
    "websocket_streaming": True,
}


@router.get("/meta")
def get_meta(db: Session = Depends(get_db)) -> dict:
    registry = get_registry()
    flags = dict(DEFAULT_FLAGS)
    for row in db.scalars(select(FeatureFlag)):
        flags[row.key] = row.enabled

    mode = settings.effective_data_mode.value
    return {
        "product_name": settings.product_name,
        "version": "0.1.0",
        "environment": settings.environment.value,
        "data_mode": mode,
        "is_demo": mode == "DEMO",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "number_format": "indian",  # lakh/crore grouping
        "disclaimers": {
            "general": disclaimers.GENERAL,
            "mode": disclaimers.DEMO_MODE if mode == "DEMO" else disclaimers.NO_GUARANTEE,
            "forecast": disclaimers.FORECAST,
            "no_guarantee": disclaimers.NO_GUARANTEE,
            "personalized_advice": disclaimers.PERSONALIZED_ADVICE_DISABLED,
        },
        "feature_flags": flags,
        "providers": registry.all_health(),
        "indices": [
            {"code": "NIFTY50", "name": "NIFTY 50"},
            {"code": "SENSEX", "name": "S&P BSE SENSEX"},
            {"code": "BANKNIFTY", "name": "NIFTY Bank"},
            {"code": "NIFTYIT", "name": "NIFTY IT"},
            {"code": "NIFTYMIDCAP", "name": "NIFTY Midcap 100"},
        ],
    }
