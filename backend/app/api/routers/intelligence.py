"""Read-only point-in-time financial research."""

from datetime import date
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import AwareDatetime

from app.api.deps import get_current_user
from app.core.indian import now_ist
from app.services import public_history
from app.services.intelligence import coverage, snapshot

router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("/coverage")
def counts() -> dict:
    return coverage()


@router.get("/snapshot")
def at_date(symbol: str = Query(min_length=1, max_length=64), as_of: AwareDatetime | None = None) -> dict:
    return snapshot(symbol, as_of)


@router.get("/reference")
def reference(
    response: Response,
    kind: Literal["equity", "index", "nav"],
    symbol: str = Query(min_length=1, max_length=64),
    end: date | None = None,
):
    response.headers["Cache-Control"] = "private, no-store"
    day = end or now_ist().date()
    if day > now_ist().date() or day.year < 1990:
        raise HTTPException(422, "Invalid end date")
    try:
        if kind == "nav":
            return public_history.nav(symbol, day)
        return public_history.history(symbol, day, kind == "index")
    except (ValueError, KeyError, IndexError, TypeError, httpx.HTTPError):
        raise HTTPException(502, "Source unavailable or no verified records for this identifier and period.") from None


@router.get("/open-research")
def open_research():
    import json

    from app.services.open_series import ROOT

    report = ROOT / "audited.json"
    if not report.is_file():
        return {}
    return json.loads(report.read_text(encoding="utf8"))
