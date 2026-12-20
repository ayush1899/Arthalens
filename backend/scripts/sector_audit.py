"""Isolated personal multisector holdout. No connection to app or order routing."""

import argparse
import hashlib
import json
from pathlib import Path

from app.ml.sector_transfer import compare
from scripts.bank_audit import HELD as OLD
from scripts.bank_audit import MANIFEST, TRAIN
from scripts.event_audit import FLOW_URL, read_flows
from scripts.expanded_tejhq import eligible
from scripts.private_equity_fit import load_panels, save
from scripts.private_tejhq import ROOT
from scripts.sector_history import END, HELD, REV, N, holdout


def summary(reports, excluded):
    lines = [
        "# Sector holdout",
        "",
        "Personal TejHQ study with provisional FII/DII flows from tietiy (CC BY 4.0).",
        "Previously studied dates. Freeze models before any test outcomes.",
        "Cumulative price returns include 10 bps per side and liquidation, excluding dividends.",
        "Blend is the prespecified comparison. Other models are diagnostic controls.",
    ]
    for ex, r in reports.items():
        if r.get("exposure"):
            lines[5] = "Candidate invests fully. Managed scales candidate. Matched scales equal weight."
        base = "blend" if r.get("exposure") else "control"
        if "defensive" in r["direction"]:
            base = "candidate"
            lines[5] = "Defensive holds half in cash. Compare half_equal and half_candidate at identical exposure."
        lo, hi = r["accuracy_interval"]
        lines.extend(
            [
                "",
                f"## {ex} from {r['entry']} through {r['exit']}",
                "",
                f"Training {len(r['train'])}. Final training label {r['last_label']}.",
                f"Held out {', '.join(r['held'])}.",
                f"Paired accuracy change interval versus {base} "
                f"({len(r.get('exposure') or range(4))} blocks) {100 * lo:+.2f} to {100 * hi:+.2f} pp.",
                f"Test coverage includes {r['test_forecast_days']} stock-days with nonbank estimates.",
                "",
                "| Model | Accuracy | Brier | Net | Double fees | Drawdown |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for k, v in r["portfolios"].items():
            m = r["direction"].get(k)
            scores = f"{m['accuracy']:.3%} | {m['brier']:.6f}" if m else "- | -"
            lines.append(
                f"| {k} | {scores} | {v['net']['return']:.3%} | {v['stress']['return']:.3%} | "
                f"{v['net']['drawdown']:.3%} |"
            )
        if r.get("attribution"):
            lines.extend(["", "| Entry | Invested | Equal gross |", "|---|---:|---:|"])
            for block in r["attribution"]:
                lines.append(f"| {block['entry']} | {block['exposure']:.2%} | {block['equal_gross']:.3%} |")
    lines.extend(["", "## Exclusions", ""] + [f"- {k} - {v}" for k, v in excluded.items()])
    return "\n".join(lines) + "\n"


FRESH = (
    "LTIM",
    "LTTS",
    "COFORGE",
    "KPITTECH",
    "TATAELXSI",
    "ZENSARTECH",
    "SONATSOFTW",
    "CYIENT",
    "KFINTECH",
    "CDSL",
    "BSE",
    "POLICYBZR",
    "PAYTM",
    "DELHIVERY",
    "MAZDOCK",
    "GRSE",
    "BDL",
    "COCHINSHIP",
    "RVNL",
    "IRFC",
    "HUDCO",
    "NHPC",
    "SJVN",
    "IREDA",
    "JSWENERGY",
    "ADANIGREEN",
    "ADANIPOWER",
    "ADANIENSOL",
    "GMRINFRA",
    "MANKIND",
    "MAXHEALTH",
    "LALPATHLAB",
    "METROPOLIS",
    "ALKEM",
    "LAURUSLABS",
    "GLAND",
    "SYNGENE",
)


def audit(offline, risk=False, followup=False):
    risk = risk or followup
    cohort = FRESH if risk else HELD
    if risk and set(FRESH) & set(HELD):
        raise ValueError("Repeated holdout")
    additions = Path(__file__).with_name("earnings_v9.json").read_bytes() if risk else b""
    if followup:
        extra = json.loads(Path(__file__).with_name("earnings_followup.json").read_bytes())
        if any(row["symbol"] not in cohort for row in extra):
            raise ValueError("Follow-up must leave training unchanged")
        additions = json.dumps(json.loads(additions) + extra, sort_keys=True).encode()
    symbols = TRAIN + OLD
    if set(symbols) & set(cohort) or len(set(symbols)) != len(symbols):
        raise ValueError("Duplicate issuer")
    path = ROOT / "flows.parquet"
    if not path.exists():
        raise FileNotFoundError("Cache the institutional flow snapshot using scripts.event_audit first")
    flows = read_flows(path)
    old = Path(__file__).with_name("research_filings.json").read_bytes()
    banks = Path(__file__).with_name("bank_results.json").read_bytes()
    sectors = Path(__file__).with_name("sector_results.json").read_bytes()
    digest = hashlib.sha256(
        (ROOT / "raw" / MANIFEST).read_bytes() + REV.encode() + additions + sectors + old + banks + path.read_bytes()
    ).hexdigest()
    out = ROOT / ("risk_v9" if risk else "sector_v8") / digest
    out.mkdir(exist_ok=True, parents=True)
    exclusions = {}
    data, _ = load_panels(ROOT, symbols, MANIFEST, exclusions)
    reports = {}
    for ex, universe in eligible(data, exclusions).items():
        train = {k: [b for b in bars if b["bar_date"] <= END] for k, bars in universe.items()}
        test = holdout(ex, [b["bar_date"] for b in train["INFY"]], exclusions, offline, cohort)
        print(ex, len(train), len(test), flush=True)
        reports[ex], models = compare(
            train,
            test,
            json.loads(old),
            flows,
            json.loads(banks),
            json.loads(sectors),
            N,
            json.loads(additions) if risk else None,
        )
        save(out / f"{ex}.json", models)
    save(out / "audit.json", {"digest": digest, "reports": reports, "exclusions": exclusions, "flows": FLOW_URL})
    prefix = "Exploratory replay after seeing the original holdout.\n\n" if followup else ""
    (out / "RESULTS.md").write_text(prefix + summary(reports, exclusions), encoding="utf8")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--personal-only", action="store_true", required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--risk", action="store_true")
    parser.add_argument("--followup", action="store_true")
    args = parser.parse_args()
    audit(args.offline, args.risk, args.followup)
