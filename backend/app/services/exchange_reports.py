"""Stage local cash-equity CSV reports without asserting authenticity or usage rights."""

import argparse
import csv
import hashlib
import json
from datetime import date, datetime
from pathlib import Path

from app.core.config import DataMode, settings
from app.providers.entitlements import agreement
from app.core.provenance import ValidationResult, LicenceClass, Provenance, ProviderMode
from app.providers.dto import BarDTO, BarSeriesDTO
from app.services.market_data_pipeline import stage_daily


def trading_day(raw: str, fallback: date | None):
    if not raw and fallback:
        return fallback
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            day = datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
        if fallback and day != fallback:
            raise ValueError("Report date mismatch")
        return day
    raise ValueError("Missing or unsupported trading date")


class Report:
    mode = ProviderMode.DELAYED

    def __init__(self, path: Path, exchange: str, as_of: date | None = None):
        if exchange not in {"NSE", "BSE"}:
            raise ValueError("Unrecognised exchange")
        self.name = exchange + "-local-csv"
        self.series = {}
        self.skipped = 0
        self.exchange = exchange
        with path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        with path.open(encoding="utf-8-sig", newline="") as source:
            for line, raw in enumerate(csv.DictReader(source), 2):
                row = {k.strip().upper(): (v or "").strip() for k, v in raw.items() if k}
                if row.get("SRC") and row["SRC"].upper() != exchange:
                    raise ValueError(f"Source mismatch on row {line}")
                if row.get("FININSTRMTP", "STK") != "STK":
                    self.skipped += 1
                    continue
                if exchange == "NSE" and (row.get("SCTYSRS") or row.get("SERIES") or "EQ") != "EQ":
                    self.skipped += 1
                    continue
                if exchange == "BSE" and row.get("SC_TYPE", "Q") != "Q":
                    self.skipped += 1
                    continue
                symbol = (row.get("TCKRSYMB") or row.get("SYMBOL") or row.get("SC_CODE") or "").upper()
                if not symbol:
                    raise ValueError(f"Missing identifier on row {line}")
                day = trading_day(row.get("TRADDT") or row.get("TIMESTAMP") or "", as_of)
                values = [
                    float(row.get(field) or row[legacy])
                    for field, legacy in (
                        ("OPNPRIC", "OPEN"),
                        ("HGHPRIC", "HIGH"),
                        ("LWPRIC", "LOW"),
                        ("CLSPRIC", "CLOSE"),
                    )
                ]
                volume = int(row.get("TTLTRADGVOL") or row.get("TOTTRDQTY") or row["NO_OF_SHRS"])
                bar = BarDTO(
                    bar_date=day,
                    open=values[0],
                    high=values[1],
                    low=values[2],
                    close=values[3],
                    adj_close=values[3],
                    volume=volume,
                )
                if symbol not in self.series:
                    provenance = Provenance(
                        provider_name=self.name,
                        mode=self.mode,
                        exchange_or_institution=exchange,
                        licence=LicenceClass.UNKNOWN,
                        raw_record_id=digest + ":" + row.get("ISIN", ""),
                    )
                    self.series[symbol] = BarSeriesDTO(symbol=symbol, exchange=exchange, bars=[], provenance=provenance)
                series = self.series[symbol]
                if series.provenance.raw_record_id != digest + ":" + row.get("ISIN", ""):
                    raise ValueError("Conflicting ISIN mappings in report")
                series.bars.append(bar)
        if not self.series:
            raise ValueError("No supported equity records")

    def get_bars(self, symbol, *, end):
        return self.series[symbol]

    def stage(self):
        if settings.data_mode != DataMode.DELAYED:
            raise ValueError("Local exchange files require DELAYED staging mode")
        for symbol, series in self.series.items():
            dates = [b.bar_date for b in series.bars]
            grant = agreement(self.name, symbol, min(dates), max(dates))
            if grant and len(dates) == len(set(dates)) and series.provenance.raw_record_id.split(":")[-1]:
                series.provenance.licence = LicenceClass.LICENSED
                series.provenance.validation = ValidationResult.PASSED
        result = stage_daily(self, self.series, self.exchange)
        result["skipped_non_equity_or_series"] = self.skipped
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exchange", choices=["NSE", "BSE"])
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--date", type=date.fromisoformat)
    args = parser.parse_args()
    for file in args.files:
        print(json.dumps(Report(file, args.exchange, args.date).stage()))
