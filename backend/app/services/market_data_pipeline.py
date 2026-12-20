"""Mode-specific daily staging with conflict quarantine and analytical exports."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from app.core.config import settings
from app.core.indian import now_utc
from app.core.logging import get_logger
from app.core.provenance import LicenceClass, ProviderMode
from app.providers.registry import get_registry

log = get_logger("market-data-pipeline")


def persist_snapshot(db=None, symbols: list[str] | None = None) -> dict:
    registry = get_registry()
    configured = [s.strip() for s in settings.report_symbols.split(",") if s.strip()]
    selected = symbols or configured or [
        str(item["symbol"]) for item in __import__("app.providers.fixtures.data", fromlist=["EQUITIES"]).EQUITIES
    ]
    return stage_daily(registry.historical, selected)


def stage_daily(provider, selected, exchange="NSE"):
    if exchange not in {"NSE", "BSE"}:
        raise ValueError("Unsupported exchange")
    root = Path("data") / "market_history" / settings.data_mode.value.lower()
    if exchange == "BSE":
        root = root / "bse"
    root.mkdir(parents=True, exist_ok=True)
    counts, failures = {}, []
    inserted = 0

    with closing(sqlite3.connect(root / "staging.sqlite", timeout=20)) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS bars (
                symbol TEXT, day TEXT, values_json TEXT, source TEXT, captured TEXT,
                PRIMARY KEY(symbol, day)
            );
            CREATE TABLE IF NOT EXISTS quarantine (
                symbol TEXT, day TEXT, values_json TEXT, reason TEXT, source TEXT, captured TEXT,
                PRIMARY KEY(symbol, day, values_json, reason)
            );
        """)
        for symbol in selected:
            if not re.fullmatch(r"[A-Za-z0-9&][A-Za-z0-9&._-]{0,63}", symbol):
                failures.append("invalid_symbol")
                continue
            symbol = symbol.upper()
            series = provider.get_bars(symbol, end=date.today())
            if not series or not series.bars:
                failures.append(symbol)
                continue
            source = series.provenance
            demo = settings.data_mode.value.upper() == "DEMO"
            if (
                series.symbol.upper() != symbol
                or series.exchange != exchange
                or series.interval != "1d"
                or (source.mode == ProviderMode.DEMO) != demo
                or (source.licence == LicenceClass.FIXTURE) != demo
            ):
                failures.append(f"{symbol}:source_mismatch")
                continue
            stamp = now_utc().isoformat()
            provenance = source.model_dump_json()
            with conn:
                for bar in series.bars:
                    day = bar.bar_date.isoformat()
                    values = [bar.open, bar.high, bar.low, bar.close, bar.adj_close, bar.volume]
                    payload = json.dumps(values)
                    reason = None
                    if (
                        not all(math.isfinite(v) for v in values)
                        or min(values[:-1]) <= 0
                        or bar.volume < 0
                        or bar.low > min(bar.open, bar.close)
                        or bar.high < max(bar.open, bar.close)
                        or bar.bar_date > date.today()
                    ):
                        reason = "invalid"
                    else:
                        existing = conn.execute(
                            "SELECT values_json FROM bars WHERE symbol=? AND day=?", (symbol, day)
                        ).fetchone()
                        if existing:
                            if json.loads(existing[0]) == values:
                                continue
                            reason = "conflict"
                    if reason:
                        failures.append(f"{symbol}:{reason}:{day}")
                        conn.execute(
                            "INSERT OR IGNORE INTO quarantine VALUES(?,?,?,?,?,?)",
                            (symbol, day, payload, reason, provenance, stamp),
                        )
                    else:
                        conn.execute("INSERT INTO bars VALUES(?,?,?,?,?)", (symbol, day, payload, provenance, stamp))
                        inserted += 1
                counts[symbol] = conn.execute("SELECT count(*) FROM bars WHERE symbol=?", (symbol,)).fetchone()[0]
    return {
        "status": "partial" if failures else "success",
        "provider": provider.name,
        "mode": provider.mode.value,
        "inserted": inserted,
        "symbols": len(counts),
        "bars_available": counts,
        "failures": failures,
        "storage": str(root.resolve()),
        "configured_history_years": settings.historical_years,
    }


def coverage(symbol: str, exchange: str = "NSE") -> dict:
    mode = settings.data_mode.value
    file = Path("data") / "market_history" / mode.lower() / "staging.sqlite"
    if exchange == "BSE":
        file = file.parent / "bse" / file.name
    elif exchange != "NSE":
        raise ValueError("Unsupported exchange")
    result = {
        "exchange": exchange,
        "symbol": symbol.upper(),
        "mode": mode,
        "bars": 0,
        "first": None,
        "last": None,
        "quarantined": 0,
        "captured": None,
    }
    if not file.is_file():
        return result
    with closing(sqlite3.connect(file.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute(
            "SELECT count(*),min(day),max(day),max(captured),"
            "(SELECT count(*) FROM quarantine WHERE symbol=?) FROM bars WHERE symbol=?",
            (symbol.upper(), symbol.upper()),
        ).fetchone()
        result.update(zip(("bars", "first", "last", "captured", "quarantined"), row, strict=True))
    return result


def export_history(exchange: str = "NSE") -> int:
    """Write an immutable analytical snapshot, publishing only after validation."""
    import uuid

    import duckdb

    root = Path("data") / "market_history" / settings.data_mode.value.lower()
    if exchange == "BSE":
        root = root / "bse"
    elif exchange != "NSE":
        raise ValueError("Unsupported exchange")
    database = root / "staging.sqlite"
    if not database.is_file():
        raise FileNotFoundError("Run snapshot ingestion first")
    target = root / uuid.uuid4().hex
    temp = target.with_suffix(".pending")
    with (
        closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as source,
        duckdb.connect() as analytical,
    ):
        analytical.execute("SET threads=2")
        analytical.execute("SET memory_limit='512MB'")
        analytical.execute("""CREATE TABLE daily(symbol VARCHAR, day DATE, open_price DOUBLE,
            high DOUBLE, low DOUBLE, close_price DOUBLE, adjusted_close DOUBLE,
            volume BIGINT, provenance JSON, captured TIMESTAMPTZ)""")
        rows = source.execute("SELECT symbol,day,values_json,source,captured FROM bars")
        count = 0
        while batch := rows.fetchmany(5000):
            analytical.executemany(
                "INSERT INTO daily VALUES (?,?,?,?,?,?,?,?,?,?)",
                [(symbol, day, *json.loads(values), info, stamp) for symbol, day, values, info, stamp in batch],
            )
            count += len(batch)
        if not count:
            return 0
        analytical.execute(
            "COPY (SELECT *,year(day) AS yr FROM daily ORDER BY symbol,day) "
            "TO ? (FORMAT PARQUET, PARTITION_BY (yr), COMPRESSION ZSTD)",
            [str(temp)],
        )
        saved = analytical.execute("SELECT count(*) FROM read_parquet(?)", [str(temp / "*" / "*.parquet")]).fetchone()[
            0
        ]
        if saved != count:
            raise ValueError("Export count mismatch")
    temp.rename(target)
    return count


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["capture", "coverage", "export"])
    parser.add_argument("symbols", nargs="*")
    parser.add_argument("--exchange", choices=["NSE", "BSE"], default="NSE")
    args = parser.parse_args()
    if args.action == "export":
        print(json.dumps({"exported": export_history(args.exchange)}))
    elif not args.symbols:
        parser.error("Provide at least one symbol")
    elif args.action == "capture":
        if args.exchange != "NSE":
            parser.error("Broker capture supports NSE only")
        print(json.dumps(persist_snapshot(symbols=args.symbols)))
    else:
        print(json.dumps([coverage(symbol, args.exchange) for symbol in args.symbols]))
