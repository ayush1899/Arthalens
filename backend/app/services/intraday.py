"""Checkpointed, read-only Upstox intraday capture into isolated Parquet files."""

import argparse
import hashlib
import math
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import duckdb

from app.core.indian import IST, now_utc
from app.providers.open_sources import BrokerMarketDataProvider
from app.providers.registry import get_registry


def validate(rows, start, stop):
    candles = {}
    for row in rows:
        stamp = datetime.fromisoformat(row[0])
        if stamp.tzinfo is None or not start <= stamp.astimezone(IST).date() <= stop:
            raise ValueError("Missing timezone or timestamp outside requested period")
        prices = tuple(map(float, row[1:5]))
        opening, high, low, close = prices
        volume = float(row[5])
        if (
            not all(math.isfinite(x) and x > 0 for x in prices)
            or low > min(opening, close)
            or high < max(opening, close)
            or not volume.is_integer()
            or volume < 0
        ):
            raise ValueError("Invalid OHLCV")
        values = (*prices, int(volume), row[6] if len(row) > 6 else None)
        if candles.setdefault(stamp, values) != values:
            raise ValueError("Conflicting candles in broker response")
    return [(stamp, *candles[stamp]) for stamp in sorted(candles)]


def capture(symbol: str, interval: str, start: date, end: date):
    provider = get_registry().historical
    if not isinstance(provider, BrokerMarketDataProvider):
        raise ValueError("A connected Upstox provider is required")
    if interval not in ("1m", "3m", "5m", "15m", "30m", "1h"):
        raise ValueError("Unsupported intraday interval")
    if start < date(2022, 1, 1) or end >= now_utc().astimezone(IST).date() or start > end:
        raise ValueError("Use completed dates starting in 2022")
    key = provider.instrument_keys.get(symbol.upper())
    if not key:
        raise ValueError("Missing instrument mapping")
    identity = hashlib.sha256(key.encode()).hexdigest()
    root = Path("data") / "intraday" / "upstox" / identity / interval
    root.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as db:
        db.execute("""CREATE TABLE bars(ts TIMESTAMPTZ, open_price DOUBLE, high DOUBLE,
                   low DOUBLE, close_price DOUBLE, volume BIGINT, oi BIGINT)""")
        while start <= end:
            stop = min(end, start + timedelta(days=27))
            file = root / f"{start}_{stop}.parquet"
            if not file.exists():
                for _, _, raw in provider.candle_windows(symbol, start, stop, interval):
                    rows = validate(raw, start, stop)
                    if not rows:
                        print(start, stop, "empty response, no checkpoint")
                        continue
                    pending = root / (uuid4().hex + ".pending")
                    db.execute("DELETE FROM bars")
                    db.executemany("INSERT INTO bars VALUES (?,?,?,?,?,?,?)", rows)
                    db.execute(
                        """COPY (SELECT *, ? AS instrument, ? AS symbol, ? AS bar_interval,
                               ? AS captured_at, 'Upstox' AS provider FROM bars ORDER BY ts)
                               TO ? (FORMAT PARQUET, COMPRESSION ZSTD)""",
                        [key, symbol.upper(), interval, now_utc(), str(pending)],
                    )
                    if db.execute("SELECT count(*) FROM read_parquet(?)", [str(pending)]).fetchone()[0] != len(rows):
                        raise ValueError("Intraday checkpoint verification failed")
                    pending.rename(file)
                    print(start, stop, len(rows), "bars captured")
                time.sleep(1)
            start = stop + timedelta(days=1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("symbol")
    parser.add_argument("interval")
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    args = parser.parse_args()
    capture(args.symbol, args.interval, args.start, args.end)
