"""Public research ledger adapters. Private document content never enters this feed."""

import hashlib
from datetime import datetime

from app.core.provenance import LicenceClass, Provenance, ProviderMode, ValidationResult
from app.providers.base import CorporateFilingsProvider, MacroEconomicDataProvider
from app.providers.dto import CorporateActionDTO, FilingDTO, MacroIndicatorDTO
from app.services.intelligence import coverage, snapshot


def source(row):
    return Provenance(
        provider_name="publication-ledger",
        mode=ProviderMode.DELAYED,
        source_url=row["source"] if row["source"].startswith("https://") else None,
        market_timestamp=datetime.fromisoformat(row["published"]),
        licence=LicenceClass.UNKNOWN,
        validation=ValidationResult.NOT_RUN,
        raw_record_id=hashlib.sha256(str(row).encode()).hexdigest(),
    )


class LedgerMacro(MacroEconomicDataProvider):
    name = "publication-ledger"
    mode = ProviderMode.DELAYED

    def health_check(self):
        return bool(coverage()["counts"].get("macro"))

    def get_indicators(self):
        from app.providers.registry import ProviderUnavailable

        rows = snapshot("")["macro"]
        if not rows:
            raise ProviderUnavailable("No published macroeconomic observations indexed")
        return [
            MacroIndicatorDTO(
                code=r["metric"].lower().replace(" ", "_"),
                name=r["metric"],
                value=r["value"],
                unit=r["unit"],
                as_of=r["effective"],
                source=r["source"],
                source_url=source(r).source_url or "",
                provenance=source(r),
            )
            for r in rows
        ]


class LedgerFilings(CorporateFilingsProvider):
    name = "publication-ledger"
    mode = ProviderMode.DELAYED

    def health_check(self):
        counts = coverage()["counts"]
        return bool(counts.get("actions") or counts.get("fundamentals"))

    def get_filings(self, symbol, exchange="NSE"):
        data = snapshot(symbol)
        if not data["security"] or data["security"]["metric"] != exchange:
            return []
        return [
            FilingDTO(
                symbol=symbol,
                exchange=exchange,
                filing_type="financial observation",
                title=row["metric"],
                filed_at=row["published"],
                source=row["source"],
                external_id=source(row).raw_record_id,
                document_url=source(row).source_url or "",
                summary=f"{row['value']} {row['unit']}",
                provenance=source(row),
            )
            for row in data["fundamentals"]
        ]

    def get_corporate_actions(self, symbol, exchange="NSE"):
        data = snapshot(symbol)
        if not data["security"] or data["security"]["metric"] != exchange:
            return []
        result = []
        for row in data["actions"]:
            factor = row["metric"] in {"bonus", "split"}
            result.append(
                CorporateActionDTO(
                    symbol=symbol,
                    exchange=exchange,
                    action_type=row["metric"],
                    ex_date=row["effective"],
                    ratio_from=1 if factor else None,
                    ratio_to=row["value"] if factor else None,
                    amount=row["value"] if row["metric"] == "dividend" else None,
                    description=row["source"],
                    source_url=source(row).source_url or "",
                    provenance=source(row),
                )
            )
        return result
