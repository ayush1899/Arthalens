"""Read-only DhanHQ historical daily bars for the delayed research store."""

import argparse
import csv
import io
import json
import os
import re
from datetime import date, datetime, timedelta

import httpx

from app.core.config import DataMode, settings
from app.core.indian import IST, now_ist
from app.core.provenance import LicenceClass, Provenance, ProviderMode, ValidationResult
from app.providers.dto import BarDTO, BarSeriesDTO
from app.providers.entitlements import agreement
from app.providers.open_sources import BrokerMarketDataProvider
from app.services.market_data_pipeline import stage_daily


def resolve(symbol, exchange):
    response = httpx.get("https://api.dhan.co/v2/instrument/" + exchange + "_EQ", timeout=60, follow_redirects=True)
    response.raise_for_status()
    matches = {
        (r["SECURITY_ID"], r["ISIN"])
        for r in csv.DictReader(io.StringIO(response.text.lstrip("\ufeff")))
        if r["EXCH_ID"] == exchange
        and r["SEGMENT"] == "E"
        and r["INSTRUMENT"] == "EQUITY"
        and r["UNDERLYING_SYMBOL"] == symbol
        and (exchange != "NSE" or r["SERIES"] == "EQ")
    }
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous equity in Dhan master")
    sid, isin = matches.pop()
    if not sid.isdigit() or not re.fullmatch("IN[A-Z0-9]{10}", isin):
        raise ValueError("Invalid equity identity")
    other = BrokerMarketDataProvider._load_instruments().get(symbol)
    if exchange == "NSE" and other and other != "NSE_EQ|" + isin:
        raise ValueError("Conflicting ISIN in instrument masters")
    return sid, isin


class DhanDaily:
    name = "dhan-historical"
    mode = ProviderMode.DELAYED

    def __init__(self, exchange, start):
        self.exchange = exchange
        self.start = start

    def get_bars(self, symbol, *, end):
        token = os.getenv("DHAN_ACCESS_TOKEN")
        if not token:
            raise ValueError("DHAN_ACCESS_TOKEN required")
        end = min(end, now_ist().date() - timedelta(days=1))
        if end < self.start or self.exchange not in {"NSE", "BSE"}:
            raise ValueError("Invalid exchange or period")
        sid, isin = resolve(symbol, self.exchange)
        bars = {}
        cursor = self.start
        while cursor <= end:
            stop = min(end + timedelta(days=1), cursor + timedelta(days=365))
            response = httpx.post(
                "https://api.dhan.co/v2/charts/historical",
                timeout=45,
                headers={"access-token": token},
                json={
                    "securityId": sid,
                    "exchangeSegment": self.exchange + "_EQ",
                    "instrument": "EQUITY",
                    "expiryCode": 0,
                    "oi": False,
                    "fromDate": cursor.isoformat(),
                    "toDate": stop.isoformat(),
                },
            )
            response.raise_for_status()
            data = response.json()
            for ts, o, h, low, c, v in zip(
                *(data[k] for k in ("timestamp", "open", "high", "low", "close", "volume")), strict=True
            ):
                day = datetime.fromtimestamp(ts, IST).date()
                if day == stop:
                    continue
                if not cursor <= day < stop or day in bars or not (0 < low <= min(o, c) <= max(o, c) <= h and v >= 0):
                    raise ValueError("Invalid Dhan bar")
                bars[day] = BarDTO(bar_date=day, open=o, high=h, low=low, close=c, adj_close=c, volume=v)
            cursor = stop
        source = Provenance(
            provider_name=self.name,
            mode=self.mode,
            exchange_or_institution=self.exchange,
            raw_record_id=f"dhan:{sid}:{isin}",
            licence=LicenceClass.UNKNOWN,
        )
        if bars and agreement(self.name + "-" + self.exchange, symbol, min(bars), max(bars)):
            source.licence = LicenceClass.LICENSED
            source.validation = ValidationResult.PASSED
        source.provider_name = self.name + "-" + self.exchange
        return BarSeriesDTO(
            symbol=symbol, exchange=self.exchange, bars=[bars[d] for d in sorted(bars)], provenance=source
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exchange", choices=["NSE", "BSE"])
    parser.add_argument("symbol", type=str.upper)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2001, 1, 1))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        print(resolve(args.symbol, args.exchange))
    elif settings.data_mode != DataMode.DELAYED:
        parser.error("Select DELAYED mode for imports")
    else:
        print(json.dumps(stage_daily(DhanDaily(args.exchange, args.start), [args.symbol], args.exchange)))
