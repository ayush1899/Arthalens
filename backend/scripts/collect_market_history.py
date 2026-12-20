"""Collect public/delayed Indian and proxy-market history into a local dataset."""

from __future__ import annotations

import json
from pathlib import Path

from app.core.indian import now_utc
from app.providers.fixtures.data import EQUITIES, INDICES
from app.providers.registry import get_registry

OUTPUT = Path(__file__).resolve().parents[1] / "data" / "market_history.jsonl"


def collect() -> dict:
    registry = get_registry()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    symbols = [item["symbol"] for item in EQUITIES]
    symbols.extend(item["code"] for item in INDICES)
    symbols.extend(["GOLD", "SILVER"])

    written = 0
    records: list[dict] = []
    for symbol in symbols:
        series = registry.historical.get_bars(symbol)
        if not series:
            continue
        for bar in series.bars:
            records.append(
                {
                    "symbol": symbol,
                    "exchange": series.exchange,
                    "interval": series.interval,
                    "bar_date": bar.bar_date.isoformat(),
                    "open": bar.open,
                    "high": bar.high,
                    "low": bar.low,
                    "close": bar.close,
                    "adj_close": bar.adj_close,
                    "volume": bar.volume,
                    "provenance": series.provenance.model_dump(mode="json"),
                }
            )
            written += 1

    with OUTPUT.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=True) + "\n")

    return {
        "collected_at": now_utc().isoformat(),
        "symbol_count": len(symbols),
        "bar_count": written,
        "output": str(OUTPUT),
    }


if __name__ == "__main__":
    print(json.dumps(collect(), indent=2))
