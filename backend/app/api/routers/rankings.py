"""Reviewable research jobs, shadow scores and audited releases."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, require_admin, require_analyst
from app.services import ranking_ops as ops

router = APIRouter(dependencies=[Depends(get_current_user)])


class Request(BaseModel):
    symbols: list[str] = Field(min_length=3, max_length=100)
    trials: int = Field(default=0, ge=0, le=50)
    costs_bps: float = Field(default=20, ge=0, le=500)


def checked(action, *args):
    try:
        return action(*args)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("")
def status():
    return ops.status()


@router.post("", status_code=202)
def submit(payload: Request, tasks: BackgroundTasks, user=Depends(require_analyst)):
    key = checked(ops.enqueue, payload.symbols, payload.trials, payload.costs_bps, str(user.id))
    tasks.add_task(ops.work)
    return {"id": key}


@router.get("/scores")
def scores(version: str | None = None):
    return checked(ops.evaluate, version)


@router.post("/{version}/promote")
def promote(version: str, user=Depends(require_admin)):
    checked(ops.transition, version, str(user.id))
    return ops.status()


@router.post("/{version}/rollback")
def rollback(version: str, user=Depends(require_admin)):
    checked(ops.transition, version, str(user.id), True)
    return ops.status()
