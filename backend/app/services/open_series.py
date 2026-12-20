"""Credential-free, fixed-source research series. No synthetic OHLCV or order routes."""

import csv
import hashlib
import json
import math
import re
from datetime import UTC, date, datetime
from itertools import pairwise
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2] / "data/open_research"
OECD = "https://sdmx.oecd.org/public/rest/v1/data/OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0/IND.M.SHARE.IX.....?format=csvfilewithlabels"
FED = "https://www.federalreserve.gov/releases/h10/hist/dat00_in.htm"
SOURCES = {
    "india_shares": (
        OECD,
        "OECD Financial market, India share prices (2015=100)",
        "monthly",
        "https://www.oecd.org/en/about/terms-conditions.html",
    ),
    "usd_inr": (
        FED,
        "Federal Reserve Board H.10, Indian rupees per US dollar",
        "daily observations",
        "https://www.federalreserve.gov/disclaimer.htm",
    ),
}


def parse(key, raw, today):
    text = raw.decode("utf-8-sig")
    values = {}
    if key == "india_shares":
        for row in csv.DictReader(text.splitlines()):
            fields = (
                "REF_AREA",
                "FREQ",
                "MEASURE",
                "UNIT_MEASURE",
                "BASE_PER",
                "OBS_STATUS",
                "UNIT_MULT",
                "METHODOLOGY",
            )
            if tuple(row[k] for k in fields) != ("IND", "M", "SHARE", "IX", "2015", "A", "0", "N"):
                raise ValueError("Unexpected OECD series metadata")
            day = date.fromisoformat(row["TIME_PERIOD"] + "-01")
            if day in values:
                raise ValueError("Duplicate month")
            if day < today.replace(day=1):
                values[day] = float(row["OBS_VALUE"])
    elif key == "usd_inr":
        if "Rates in Indian rupees per U.S. dollar" not in text:
            raise ValueError("Incorrect currency")
        for stamp, quote in re.findall(
            r"<th [^>]*>\s*(\d{1,2}-[A-Z]{3}-\d{2})\s*</th>\s*<td [^>]*>\s*([^<]+)</td>", text
        ):
            day = datetime.strptime(stamp, "%d-%b-%y").date()
            if day in values or day > today:
                raise ValueError("Duplicate or future observation")
            if quote.strip() != "ND":
                values[day] = float(quote)
    else:
        raise ValueError("Unsupported series")
    days = sorted(values)
    if len(days) < 2 or any(not math.isfinite(v) or v <= 0 for v in values.values()):
        raise ValueError("Missing or invalid observations")
    for a, b in pairwise(days):
        if key == "india_shares" and (b.year - a.year) * 12 + b.month - a.month != 1:
            raise ValueError("Missing month")
        if key == "usd_inr" and (b - a).days > 10:
            raise ValueError("Unexpected exchange-rate gap")
    return [(d.isoformat()[:7] if key == "india_shares" else d.isoformat(), values[d]) for d in days]


def acquire(key):
    url, source, frequency, terms = SOURCES[key]
    response = httpx.get(url, timeout=60)
    response.raise_for_status()
    raw = response.content
    stamp = datetime.now(UTC)
    series = parse(key, raw, stamp.date())
    if len(series) < (300 if key == "india_shares" else 6000):
        raise ValueError("Truncated history")
    digest = hashlib.sha256(raw).hexdigest()
    folder = ROOT / key / digest
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "source.bin").write_bytes(raw)
    meta = {
        "source": source,
        "url": url,
        "terms": terms,
        "retrieved": stamp.isoformat(),
        "sha256": digest,
        "frequency": frequency,
        "first": series[0][0],
        "last": series[-1][0],
        "observations": len(series),
    }
    (folder / "receipt.json").write_text(json.dumps(meta, indent=2), encoding="utf8")
    return folder, meta, series
