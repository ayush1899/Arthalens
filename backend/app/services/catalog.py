"""Instrument catalog: search and lookup.

Backed by the fixture universe so search works even before any DB seed, and
also used to seed the ``instruments``/``exchanges`` tables.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings, DataMode
from app.models.market import Exchange, Instrument
from app.providers.fixtures import data as fx


def list_universe() -> list[dict]:
    if settings.data_mode != DataMode.DEMO:
        from app.providers.open_sources import BrokerMarketDataProvider

        mapping = BrokerMarketDataProvider._load_instruments()
        return [
            dict(symbol=symbol, name=symbol, sector="", industry="", exchange="NSE",
                 instrument_type="EQUITY", isin=key.split("|")[-1])
            for symbol, key in mapping.items()
            if key.startswith("NSE_EQ|")
        ]
    return [
        {
            "symbol": e["symbol"],
            "name": e["name"],
            "sector": e["sector"],
            "industry": e["industry"],
            "exchange": "NSE",
            "instrument_type": "EQUITY",
        }
        for e in fx.EQUITIES
    ]


def search(query: str, limit: int = 20) -> list[dict]:
    q = query.strip().lower()
    if not q:
        return list_universe()[:limit]
    results = [row for row in list_universe() if q in row["symbol"].lower() or q in row["name"].lower()]
    return results[:limit]


def get_instrument_meta(symbol: str) -> dict | None:
    for row in list_universe():
        if row["symbol"] == symbol.upper():
            return row
    return None


def seed_exchanges_and_instruments(db: Session) -> int:
    """Idempotently seed exchanges and instruments. Returns count of instruments."""
    exchanges = {
        "NSE": ("National Stock Exchange of India", "Asia/Kolkata"),
        "BSE": ("BSE Ltd", "Asia/Kolkata"),
    }
    code_to_ex: dict[str, Exchange] = {}
    for code, (name, tz) in exchanges.items():
        ex = db.scalar(select(Exchange).where(Exchange.code == code))
        if not ex:
            ex = Exchange(code=code, name=name, timezone=tz, country="IN")
            db.add(ex)
            db.flush()
        code_to_ex[code] = ex

    nse = code_to_ex["NSE"]
    count = 0
    for e in list_universe():
        exists = db.scalar(select(Instrument).where(Instrument.exchange_id == nse.id, Instrument.symbol == e["symbol"]))
        if not exists:
            db.add(
                Instrument(
                    exchange_id=nse.id,
                    symbol=e["symbol"],
                    name=e["name"],
                    instrument_type="EQUITY",
                    sector=e["sector"],
                    industry=e["industry"],
                    isin=e.get("isin"),
                )
            )
            count += 1
    # indices as instruments too (type INDEX)
    for idx in fx.INDICES:
        exists = db.scalar(select(Instrument).where(Instrument.exchange_id == nse.id, Instrument.symbol == idx["code"]))
        if not exists:
            db.add(
                Instrument(
                    exchange_id=nse.id,
                    symbol=idx["code"],
                    name=idx["name"],
                    instrument_type="INDEX",
                    sector="Index",
                )
            )
            count += 1
    db.flush()
    return count


def get_instrument(db: Session, symbol: str, exchange: str = "NSE") -> Instrument | None:
    ex = db.scalar(select(Exchange).where(Exchange.code == exchange))
    if not ex:
        return None
    return db.scalar(select(Instrument).where(Instrument.exchange_id == ex.id, Instrument.symbol == symbol.upper()))
