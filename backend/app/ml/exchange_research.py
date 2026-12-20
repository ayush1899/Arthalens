"""Keyless single-stock history validation and permission-scoped dual-exchange research."""

import argparse
import hashlib
import json
import re
import time
from datetime import date
from itertools import pairwise
from pathlib import Path
from uuid import uuid4

import httpx

from app.core.config import DataMode, settings
from app.core.indian import now_ist
from app.ml import ranker
from app.ml.equity_baseline import parse_bars, single_stock
from app.providers.dhan_history import resolve
from app.providers.entitlements import agreement

EXCHANGES = ("NSE", "BSE")
SOURCE = "https://api.tejhq.dev/v1/ohlcv"


def read_series(exchange, symbol, start, end):
    for attempt in range(3):
        response = httpx.get(
            f"{SOURCE}/{exchange.lower()}/{symbol}",
            params={"from": start.isoformat(), "to": end.isoformat()},
            timeout=35,
        )
        if response.status_code != 429 or attempt == 2:
            break
        delay = response.headers.get("Retry-After", "65")
        if not delay.isdigit() or int(delay) > 120:
            break
        time.sleep(max(1, int(delay)))
    response.raise_for_status()
    return parse_bars(exchange, symbol, start, end, response.json()), hashlib.sha256(response.content).hexdigest()


def permissions(symbols, start, end):
    return {ex: all(agreement("tejhq-" + ex, s, start, end) for s in symbols) for ex in EXCHANGES}


def run(symbols, start, end, train=False):
    names = sorted(set(symbols))
    if not 1 <= len(names) <= 10 or not all(re.fullmatch("[A-Z0-9][A-Z0-9&._-]{0,39}", s) for s in names):
        raise ValueError("Invalid symbols")
    if not date(2024, 7, 8) <= start < end < now_ist().date():
        raise ValueError("Use completed dates in joint coverage starting 2024-07-08")
    allowed = permissions(names, start, end)
    if train and (settings.data_mode != DataMode.DELAYED or not all(allowed.values())):
        raise PermissionError("Requires DELAYED mode and documented training rights covering both exchanges")

    report = {"source": SOURCE, "training_authorised": allowed, "coverage": {}, "production_eligible": False}
    panels = {}
    for ex in EXCHANGES:
        panels[ex] = {}
        for name in names:
            bars, digest = read_series(ex, name, start, end)
            jumps = [str(b["bar_date"]) for a, b in pairwise(bars) if abs(b["open"] / a["close"] - 1) > 0.25]
            report["coverage"][ex + ":" + name] = {
                "count": len(bars),
                "first": str(bars[0]["bar_date"]),
                "last": str(bars[-1]["bar_date"]),
                "large_gaps": jumps,
                "digest": digest,
            }
            panels[ex][name] = bars
    if not train:
        return report
    if any(item["large_gaps"] for item in report["coverage"].values()):
        raise ValueError("Review large overnight gaps and corporate actions before training")
    for name in names:
        identities = {resolve(name, ex)[1] for ex in EXCHANGES}
        if len(identities) != 1:
            raise ValueError("Current security identifiers disagree")
        for ex in EXCHANGES:
            report["coverage"][ex + ":" + name]["current_isin"] = next(iter(identities))
    if len(names) >= 3:
        for panel in panels.values():
            ranker.panel(panel)
    if not all(permissions(names, start, end).values()):
        raise PermissionError("Training scope expired")
    result = {}
    models = {}
    for ex, panel in panels.items():
        for index, name in enumerate(names):
            blob, metrics = single_stock(panel[name])
            key = f"{ex}-{index}"
            models[key] = blob
            result[key] = dict(metrics, symbol=name)
        if len(names) < 3:
            continue
        blob, metrics = ranker.train(panel)
        digest = hashlib.sha256(blob).hexdigest()
        model = ranker.load_model(blob, digest, metrics)
        ranker.ranking(panel, model, metrics)
        result[ex] = dict(metrics, sha256=digest)
        models[ex] = blob
    report["evaluations"] = result
    folder = Path("data/exchange_research") / uuid4().hex
    folder.mkdir(parents=True)
    for ex, blob in models.items():
        (folder / f"{ex}.ubj").write_bytes(blob)
    report["output"] = str(folder)
    (folder / "results.json").write_text(json.dumps(report, allow_nan=False, indent=2), encoding="utf8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("symbols", nargs="+", type=str.upper)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--train", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.symbols, args.start, args.end, args.train), indent=2))
