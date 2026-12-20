"""Load FRED observations and publication-stamped RBI and MOSPI CSV extracts."""

import argparse
import csv
import json
import logging
import os
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from app.core.config import DataMode, settings
from app.core.indian import now_utc
from app.services.intelligence import Event, ingest


def _exclude_fred_request(record):
    return "api.stlouisfed.org" not in record.getMessage() and "api_key=" not in record.getMessage()


for _name in ("httpx", "httpcore.http11", "httpcore.connection", "httpcore.http2"):
    logging.getLogger(_name).addFilter(_exclude_fred_request)


def fred(series, unit, start):
    token = os.environ.get("FRED_API_KEY")
    if not token or not re.fullmatch(r"[A-Z0-9_]{1,64}", series):
        raise ValueError("FRED_API_KEY and valid series ID required")
    events = []
    offset = 0
    with httpx.Client(timeout=25) as client:
        while True:
            try:
                response = client.get(
                    "https://api.stlouisfed.org/fred/series/observations",
                    params={
                        "series_id": series,
                        "observation_start": start.isoformat(),
                        "file_type": "json",
                        "api_key": token,
                        "offset": offset,
                        "limit": 5000,
                    },
                )
                response.raise_for_status()
                payload = response.json()
            except (ValueError, httpx.HTTPError):
                raise ValueError("FRED retrieval failed. Check credentials, access and series.") from None
            rows = payload["observations"]
            received = now_utc()
            for row in rows:
                if row["value"] == ".":
                    continue
                events.append(
                    Event(
                        kind="macro",
                        security_id="MARKET",
                        metric=series,
                        effective=row["date"],
                        published=received,
                        source="https://fred.stlouisfed.org/series/" + series,
                        value=row["value"],
                        unit=unit,
                    )
                )
            offset += len(rows)
            if offset >= int(payload["count"]):
                return events
            if not rows:
                raise ValueError("Incomplete FRED page")


def domestic(path, provider):
    hosts = {"RBI": ("rbi.org.in",), "MOSPI": ("mospi.gov.in", "mospi.nic.in")}[provider]
    events = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            url = urlsplit(row["source"])
            if (
                url.scheme != "https"
                or not url.hostname
                or not any(url.hostname == h or url.hostname.endswith("." + h) for h in hosts)
            ):
                raise ValueError("Expected official HTTPS reference")
            events.append(
                Event(
                    kind="macro",
                    security_id="MARKET",
                    metric=row["metric"],
                    effective=date.fromisoformat(row["effective"]),
                    published=datetime.fromisoformat(row["published"]),
                    source=row["source"],
                    value=row["value"],
                    unit=row["unit"],
                )
            )
    return events


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("provider", choices=("RBI", "MOSPI", "FRED"))
    parser.add_argument("input", help="CSV path or FRED series identifier")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2000, 1, 1))
    parser.add_argument("--unit")
    args = parser.parse_args()
    if settings.data_mode != DataMode.DELAYED:
        parser.error("Use DELAYED mode")
    if args.provider == "FRED":
        if not args.unit:
            parser.error("Specify the official series unit using --unit")
        events = fred(args.input, args.unit, args.start)
    else:
        events = domestic(Path(args.input), args.provider)
    print(json.dumps({"inserted": ingest(events)}))


if __name__ == "__main__":
    main()
