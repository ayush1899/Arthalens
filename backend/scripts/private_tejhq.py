"""Isolated personal research only. Never registered with the application or deployment."""

import argparse
import hashlib
import json
import time
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1] / "data/private_tejhq"
TERMS = "https://tejhq.dev/data-terms"
START = {"NSE": "2010-01-04", "BSE": "2024-07-08"}
SYMBOLS = ("INFY", "ITC", "TCS", "RELIANCE", "HDFCBANK")


def fetch(symbols=SYMBOLS, manifest_name='manifest.json'):
    root = ROOT / "raw"
    root.mkdir(parents=True, exist_ok=True)
    last = 0

    def get(path):
        nonlocal last
        for attempt in range(3):
            time.sleep(max(0, last + 2.3 - time.monotonic()))
            last = time.monotonic()
            try:
                response = httpx.get("https://api.tejhq.dev/v1/" + path, timeout=60)
                response.raise_for_status()
                response.json()
                return response.content
            except httpx.HTTPStatusError as e:
                if e.response.status_code not in (429, 502, 503, 504) or attempt == 2:
                    raise
                delay = e.response.headers.get("Retry-After", "12")
                if not delay.isdigit() or int(delay) > 120:
                    raise
                time.sleep(int(delay))
            except httpx.TransportError:
                if attempt == 2:
                    raise
        raise RuntimeError("Download failed")

    status = json.loads(get("status"))
    end = date.fromisoformat(status["trading_date"])
    if end > datetime.now(UTC).date():
        raise ValueError("Future trading date")
    paths = {s: "actions/" + s for s in symbols}
    for ex, start in START.items():
        for s in (*symbols, "INFOSYSTCH") if ex == "NSE" else symbols:
            paths[ex + "-" + s] = f"ohlcv/{ex.lower()}/{s}?from={start}&to={end}"
    receipts = {}
    for key, path in paths.items():
        dest = root / f"{key}-{end}.json"
        if not dest.exists():
            data = get(path)
            json.loads(data)["data"]
            dest.write_bytes(data)
        raw = dest.read_bytes()
        payload = json.loads(raw)
        receipts[key] = {"file": dest.name, "endpoint": path, "sha256": hashlib.sha256(raw).hexdigest()}
        print(key, len(payload["data"]), flush=True)
    manifest = {"terms": TERMS, "scope": "individual research only", "end": str(end), "files": receipts}
    (root / manifest_name).write_text(json.dumps(manifest, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--personal-only", action="store_true", required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if not args.offline:
        fetch()
    from scripts.private_equity_fit import extended, fit, summarize

    fit()
    extended()
    summarize()
