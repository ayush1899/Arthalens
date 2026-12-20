"""Append-only, publication-aware research ledger. Preserves the source and availability of each revision."""

import argparse
import csv
import hashlib
import io
import json
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from app.core.config import DataMode, settings
from app.core.indian import IST, now_utc


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal[
        "security",
        "membership",
        "actions",
        "fundamentals",
        "institutional",
        "macro",
        "futures",
        "delivery",
        "ownership",
    ]
    security_id: str = Field(min_length=1, max_length=80)
    metric: str = Field(min_length=1, max_length=150)
    effective: date
    published: AwareDatetime
    source: str = Field(min_length=1, max_length=512)
    value: FiniteFloat
    unit: str = Field(min_length=1, max_length=64)
    symbol: str | None = None
    isin: str | None = None
    sector: str | None = None
    expiry: date | None = None
    oi: int | None = Field(default=None, ge=0)
    spot: FiniteFloat | None = Field(default=None, gt=0)
    preliminary: bool = False

    @model_validator(mode="after")
    def validate_event(self):
        self.published = self.published.astimezone(UTC)
        if self.security_id == "MARKET" and self.kind not in ("institutional", "macro"):
            raise ValueError("Market identifier is reserved")
        if self.kind in ("security", "membership") and self.value not in (0, 1):
            raise ValueError("Expected active flag")
        if self.kind == "security" and not self.symbol:
            raise ValueError("Security symbol required")
        if self.kind == "futures" and (
            not self.expiry or self.expiry < self.effective or self.oi is None or not self.spot or self.value <= 0
        ):
            raise ValueError("Invalid contract or missing spot/OI")
        if self.kind == "actions" and self.metric in ("split", "bonus") and self.value <= 0:
            raise ValueError("Expected positive shares-after / shares-before ratio")
        if self.kind in ("ownership", "delivery") and self.unit == "%" and not 0 <= self.value <= 100:
            raise ValueError("Invalid percentage")
        return self


def connect():
    path = Path("data") / "intelligence" / settings.data_mode.value.lower()
    path.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path / "ledger.sqlite3", timeout=10)
    db.execute("""CREATE TABLE IF NOT EXISTS facts(
        id TEXT,kind TEXT,metric TEXT,expiry TEXT,day TEXT,publication TEXT,
        payload TEXT,ingested TEXT, PRIMARY KEY(id,kind,metric,expiry,day,publication))""")
    return db


def ingest(events, *, complete_index=False):
    received = now_utc().isoformat()
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if complete_index:
            first = events[0]
            current = {event.security_id for event in events}
            previous = db.execute(
                """SELECT id FROM (
                SELECT id,payload,row_number() OVER(PARTITION BY id ORDER BY day DESC,publication DESC) AS pos
                FROM facts WHERE kind='membership' AND metric='NIFTY 50' AND publication<=? AND day<=?)
                WHERE pos=1 AND json_extract(payload,'$.value')=1""",
                (first.published.isoformat(), first.effective.isoformat()),
            )
            events = [
                *events,
                *(
                    Event(
                        kind="membership",
                        metric="NIFTY 50",
                        security_id=identity,
                        effective=first.effective,
                        published=first.published,
                        source=first.source,
                        value=0,
                        unit="flag",
                    )
                    for (identity,) in previous
                    if identity not in current
                ),
            ]
        for item in events:
            event = Event.model_validate(item)
            if event.kind == "macro" and event.source.startswith("https://api.worldbank.org/"):
                existing = db.execute(
                    """SELECT payload FROM facts WHERE id=? AND kind='macro' AND metric=?
                    AND day=? AND json_extract(payload,'$.source')=?""",
                    (event.security_id, event.metric, event.effective.isoformat(), event.source),
                ).fetchone()
                if existing:
                    if json.loads(existing[0])["value"] != event.value:
                        raise ValueError("Changed value for same macro vintage")
                    continue
            key = (
                event.security_id,
                event.kind,
                event.metric,
                str(event.expiry or ""),
                event.effective.isoformat(),
                event.published.isoformat(),
            )
            payload = event.model_dump_json()
            cur = db.execute("INSERT OR IGNORE INTO facts VALUES(?,?,?,?,?,?,?,?)", (*key, payload, received))
            if not cur.rowcount:
                old = db.execute(
                    "SELECT payload FROM facts WHERE (id,kind,metric,expiry,day,publication)=(?,?,?,?,?,?)", key
                ).fetchone()
                if old[0] != payload:
                    raise ValueError("Conflicting same-vintage observations; import rolled back")
        return db.total_changes


def coverage():
    with closing(connect()) as db:
        counts = dict(db.execute("SELECT kind,count(*) FROM facts GROUP BY kind"))
    return {"mode": settings.data_mode.value, "counts": counts}


def snapshot(symbol: str, as_of: datetime | None = None):
    cutoff = as_of or now_utc()
    if cutoff.tzinfo is None:
        raise ValueError("Timezone required")
    day = cutoff.astimezone(IST).date().isoformat()
    timestamp = cutoff.astimezone(UTC).isoformat()
    symbol = symbol.upper()
    with closing(connect()) as db:

        def rows(condition, args):
            return [
                dict(json.loads(payload), ingested=stamp)
                for payload, stamp in db.execute(
                    f"""
                SELECT payload,ingested FROM (
                  SELECT *,row_number() OVER(
                    PARTITION BY id,kind,metric,expiry,day ORDER BY publication DESC) AS priority
                  FROM facts WHERE publication<=? AND day<=? AND {condition})
                WHERE priority=1 ORDER BY day DESC,publication DESC""",
                    (timestamp, day, *args),
                )
            ]

        identities = {}
        for record in rows("kind='security'", ()):
            identities.setdefault(record["security_id"], record)
        matches = [r for r in identities.values() if r["symbol"].upper() == symbol and r["value"]]
        security = matches[0] if len(matches) == 1 else None
        records = rows("id IN (?,?) AND kind!='security'", ("MARKET", security["security_id"] if security else None))
    result = {
        "mode": settings.data_mode.value,
        "symbol": symbol,
        "as_of": timestamp,
        "security": security,
        "resolution": "active" if security else "ambiguous" if matches else "unresolved",
        "actions": [],
        "membership": [],
        "macro": [],
        "fundamentals": [],
        "institutional": [],
        "futures": [],
        "delivery": [],
        "ownership": [],
        "share_factor": 1.0,
    }
    seen = {}
    for row in reversed(records):
        kind = row["kind"]
        key = (kind, row["metric"], row["expiry"], row["unit"], row["security_id"])
        previous = seen.get(key)
        seen[key] = row
        if kind == "actions":
            if row["metric"] in ("split", "bonus"):
                result["share_factor"] *= row["value"]
            result[kind].append(row)
        if previous:
            row["change"] = row["value"] - previous["value"]
        if kind == "futures":
            row["basis"] = row["value"] - row["spot"]
            if previous:
                delta = row["oi"] - previous["oi"]
                row["oi_change"] = delta
                row["positioning_inference"] = (
                    "unchanged"
                    if not delta or not row["change"]
                    else ("long buildup" if row["change"] > 0 else "short buildup")
                    if delta > 0
                    else ("short covering" if row["change"] > 0 else "long unwinding")
                )
    for row in seen.values():
        kind = row["kind"]
        if (
            kind == "actions"
            or (kind == "membership" and not row["value"])
            or (kind == "futures" and row["expiry"] < day)
        ):
            continue
        result[kind].append(row)
    total = sum(r["oi"] for r in result["futures"])
    if total:
        nearest = min(r["expiry"] for r in result["futures"])
        result["later_expiry_oi_share"] = sum(r["oi"] for r in result["futures"] if r["expiry"] > nearest) / total
    result["sector_rotation"] = relative_strength(records)
    return result


SECTORS = {
    "NIFTY AUTO",
    "NIFTY BANK",
    "NIFTY FMCG",
    "NIFTY IT",
    "NIFTY MEDIA",
    "NIFTY METAL",
    "NIFTY PHARMA",
    "NIFTY REALTY",
    "NIFTY PSU BANK",
    "NIFTY PRIVATE BANK",
    "NIFTY FINANCIAL SERVICES",
    "NIFTY HEALTHCARE INDEX",
    "NIFTY OIL & GAS",
    "NIFTY CONSUMER DURABLES",
}


def index_closes(text, publication, source):
    for row in csv.DictReader(io.StringIO(text)):
        fields = {key.strip().lower(): value.strip() for key, value in row.items()}
        name = fields["index name"].upper()
        if name not in SECTORS | {"NIFTY 50", "INDIA VIX"}:
            continue
        close = float(fields["closing index value"].replace(",", ""))
        day = datetime.strptime(fields["index date"], "%d-%m-%Y").date()
        if close <= 0 or publication.astimezone(IST) < datetime.combine(day, datetime.min.time(), IST).replace(
            hour=15, minute=30
        ):
            raise ValueError("Invalid index close or publication time")
        yield Event(
            kind="macro",
            security_id="MARKET",
            metric=name,
            value=close,
            effective=day,
            published=publication,
            source=source,
            unit="points",
        )


def relative_strength(records):
    prices = {}
    for row in records:
        if row["kind"] == "macro" and row["unit"] == "points" and row["value"] > 0:
            prices.setdefault(row["metric"], {})[row["effective"]] = row
    market = prices.get("NIFTY 50", {})
    dates = sorted(market)[-21:]
    if len(dates) < 21:
        return []
    start, end = dates[0], dates[-1]
    result = []
    for name in SECTORS:
        series = prices.get(name, {})
        if not all(day in series for day in dates):
            continue
        inputs = [s[d] for s in (series, market) for d in (start, end)]
        excess = series[end]["value"] / series[start]["value"] - market[end]["value"] / market[start]["value"]
        result.append(
            {
                "metric": name + " vs NIFTY 50 over 20 observations",
                "effective": end,
                "published": max(r["published"] for r in inputs),
                "unit": "percentage points",
                "value": round(100 * excess, 6),
                "source": " | ".join(sorted({r["source"] for r in inputs})),
            }
        )
    return sorted(result, key=lambda r: (-r["value"], r["metric"]))


def fetch_macro():
    """World Bank current vintage, never backdate its publication."""
    url = "https://api.worldbank.org/v2/country/IND/indicator/NY.GDP.MKTP.KD.ZG?format=json"
    response = httpx.get(url, timeout=25)
    response.raise_for_status()
    metadata, rows = response.json()
    if not rows or not metadata.get("lastupdated"):
        raise ValueError("Missing vintage metadata")
    stamp = now_utc()
    events = []
    for row in rows:
        if row["countryiso3code"] != "IND" or row["indicator"]["id"] != "NY.GDP.MKTP.KD.ZG":
            raise ValueError("Unexpected macroeconomic series")
        if row["value"] is not None:
            events.append(
                Event(
                    kind="macro",
                    security_id="MARKET",
                    metric="India GDP growth (annual)",
                    effective=date(int(row["date"]), 12, 31),
                    published=stamp,
                    source=url + "#" + metadata["lastupdated"],
                    value=row["value"],
                    unit="%",
                )
            )
    return ingest(events)


def index_events(data, publication, source):
    rows = csv.DictReader(io.StringIO(data))
    for row in rows:
        isin = row["ISIN Code"].strip()
        if len(isin) != 12 or row["Series"].strip() != "EQ":
            raise ValueError("Invalid NIFTY constituent")
        event = {
            "security_id": "NSE:" + isin,
            "isin": isin,
            "symbol": row["Symbol"].strip().upper(),
            "effective": publication.astimezone(IST).date(),
            "published": publication,
            "value": 1,
            "source": source,
            "unit": "flag",
            "sector": row["Industry"],
        }
        yield Event(kind="security", metric="NSE", **event)
        yield Event(kind="membership", metric="NIFTY 50", **event)


def participant_events(data, day, publication, source):
    lines = data.splitlines()
    first = next(i for i, line in enumerate(lines) if "client type" in line.lower())
    for raw in csv.DictReader(lines[first:]):
        row = {" ".join(k.lower().split()): v for k, v in raw.items() if k}
        client = row["client type"].strip().upper()
        if client not in ("FII", "DII", "PRO", "CLIENT"):
            continue
        for segment in ("index", "stock"):
            prefix = "future " + segment + " "
            net = int(row[prefix + "long"].strip()) - int(row[prefix + "short"].strip())
            yield Event(
                kind="institutional",
                metric=f"{client} {segment} net futures OI",
                security_id="MARKET",
                effective=day,
                published=publication,
                source=source,
                value=net,
                unit="contracts",
            )


def from_master(path):
    """Current identities only. Never infer historical eligibility from today's master."""
    from app.providers.upstox_auth import MASTER

    stamp = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    for symbol, key in json.loads(path.read_text(encoding="utf8")).items():
        if not key.startswith("NSE_EQ|"):
            continue
        isin = key.split("|", 1)[1]
        if len(isin) != 12:
            raise ValueError("Invalid ISIN in broker map")
        yield Event(
            kind="security",
            metric="NSE",
            symbol=symbol,
            isin=isin,
            security_id="NSE:" + isin,
            source=MASTER,
            unit="flag",
            value=1,
            published=stamp,
            effective=stamp.astimezone(IST).date(),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["import", "nifty", "indices", "participants", "master", "macro", "snapshot", "coverage"]
    )
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--symbol", default="RELIANCE")
    parser.add_argument("--timestamp", type=datetime.fromisoformat)
    parser.add_argument("--date", type=date.fromisoformat)
    args = parser.parse_args()
    if args.timestamp and not args.timestamp.tzinfo:
        parser.error("Use ISO timestamp with timezone")
    if args.action == "snapshot":
        return snapshot(args.symbol, args.timestamp)
    if args.action == "coverage":
        return coverage()
    if settings.data_mode != DataMode.DELAYED:
        parser.error("Use DELAYED mode for research imports")
    if args.action == "master":
        from app.providers.upstox_auth import DEFAULT_MASTER

        return {"inserted": ingest(list(from_master(DEFAULT_MASTER)))}
    if args.action == "macro":
        return {"inserted": fetch_macro()}
    if args.action == "participants" and not args.date:
        parser.error("--date is required")
    if args.action == "nifty" and not args.file:
        source = "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv"
        response = httpx.get(source, timeout=25)
        response.raise_for_status()
        data = response.content
        publication = now_utc()
    else:
        if not args.file:
            parser.error("File required")
        data = args.file.read_bytes()
        source = args.file.name + "#" + hashlib.sha256(data).hexdigest()
        publication = args.timestamp or now_utc()
    text = data.decode("utf-8-sig")
    if args.action == "nifty":
        events = list(index_events(text, publication, source))
        if len(events) != 100 or len({e.security_id for e in events}) != 50:
            raise ValueError("Expected full NIFTY 50 file")
    elif args.action == "indices":
        events = list(index_closes(text, publication, source))
    elif args.action == "participants":
        events = list(participant_events(text, args.date, publication, source))
    else:
        events = [Event.model_validate_json(line) for line in text.splitlines() if line.strip()]
    if not events:
        raise ValueError("Empty report")
    return {"inserted": ingest(events, complete_index=args.action == "nifty")}


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))


def nifty_members():
    at = now_utc()
    with closing(connect()) as db:
        rows = db.execute(
            """SELECT id FROM (
                SELECT id,payload,row_number() OVER(PARTITION BY id ORDER BY day DESC,publication DESC) AS pos
                FROM facts WHERE kind='membership' AND metric='NIFTY 50' AND publication<=? AND day<=?)
                WHERE pos=1 AND json_extract(payload,'$.value')=1""",
            (at.isoformat(), at.astimezone(IST).date().isoformat()),
        )
        return {row[0] for row in rows}
