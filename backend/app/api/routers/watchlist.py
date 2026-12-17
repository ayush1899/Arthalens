"""Watchlists (per-user), with live demo quotes for members."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.errors import NotFoundError
from app.models.portfolio import Watchlist, WatchlistItem
from app.models.user import User
from app.providers.registry import get_registry
from app.schemas.portfolio import WatchlistCreate, WatchlistItemCreate

router = APIRouter()


def _owned(db: Session, wid: str, user: User) -> Watchlist:
    w = db.get(Watchlist, wid)
    if not w or w.user_id != user.id:
        raise NotFoundError("Watchlist not found.")
    return w


@router.get("")
def list_watchlists(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    rows = db.scalars(select(Watchlist).where(Watchlist.user_id == user.id))
    return [{"id": w.id, "name": w.name, "item_count": len(w.items)} for w in rows]


@router.post("", status_code=201)
def create_watchlist(
    payload: WatchlistCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    w = Watchlist(user_id=user.id, name=payload.name)
    db.add(w)
    db.commit()
    db.refresh(w)
    return {"id": w.id, "name": w.name, "item_count": 0}


@router.get("/{wid}")
def get_watchlist(wid: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    w = _owned(db, wid, user)
    registry = get_registry()
    items = []
    for item in sorted(w.items, key=lambda x: x.sort_order):
        quote = registry.market.get_quote(item.symbol, item.exchange)
        items.append(
            {
                "id": item.id,
                "symbol": item.symbol,
                "exchange": item.exchange,
                "quote": quote.model_dump(mode="json") if quote else None,
            }
        )
    return {"id": w.id, "name": w.name, "items": items}


@router.post("/{wid}/items", status_code=201)
def add_item(
    wid: str,
    payload: WatchlistItemCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    w = _owned(db, wid, user)
    item = WatchlistItem(
        watchlist_id=w.id,
        symbol=payload.symbol.upper(),
        exchange=payload.exchange.upper(),
        sort_order=len(w.items),
    )
    db.add(item)
    db.commit()
    return {"status": "added", "item_id": item.id}


@router.delete("/{wid}/items/{item_id}")
def remove_item(wid: str, item_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    w = _owned(db, wid, user)
    item = db.get(WatchlistItem, item_id)
    if not item or item.watchlist_id != w.id:
        raise NotFoundError("Item not found.")
    db.delete(item)
    db.commit()
    return {"status": "removed"}


@router.delete("/{wid}")
def delete_watchlist(wid: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    w = _owned(db, wid, user)
    db.delete(w)
    db.commit()
    return {"status": "deleted"}
