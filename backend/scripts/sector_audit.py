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
        lo, hi = r["accuracy_interval"]
        lines.extend(
            [
                "",
                f"## {ex} from {r['entry']} through {r['exit']}",
                "",
                f"Training {len(r['train'])}. Final training label {r['last_label']}.",
                f"Held out {', '.join(r['held'])}.",
                f"Paired accuracy change interval versus control (4 blocks) {100 * lo:+.2f} to {100 * hi:+.2f} pp.",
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
    lines.extend(["", "## Exclusions", ""] + [f"- {k} - {v}" for k, v in excluded.items()])
    return "\n".join(lines) + "\n"


def audit(offline):
    symbols = TRAIN + OLD
    if set(symbols) & set(HELD) or len(set(symbols)) != len(symbols):
        raise ValueError("Duplicate issuer")
    path = ROOT / "flows.parquet"
    if not path.exists():
        raise FileNotFoundError("Cache the institutional flow snapshot using scripts.event_audit first")
    flows = read_flows(path)
    old = Path(__file__).with_name("research_filings.json").read_bytes()
    banks = Path(__file__).with_name("bank_results.json").read_bytes()
    sectors = Path(__file__).with_name("sector_results.json").read_bytes()
    digest = hashlib.sha256(
        (ROOT / "raw" / MANIFEST).read_bytes() + REV.encode() + sectors + old + banks + path.read_bytes()
    ).hexdigest()
    out = ROOT / "sector_v8" / digest
    out.mkdir(exist_ok=True, parents=True)
    exclusions = {}
    data, _ = load_panels(ROOT, symbols, MANIFEST, exclusions)
    reports = {}
    for ex, universe in eligible(data, exclusions).items():
        train = {k: [b for b in bars if b["bar_date"] <= END] for k, bars in universe.items()}
        test = holdout(ex, [b["bar_date"] for b in train["INFY"]], exclusions, offline)
        print(ex, len(train), len(test), flush=True)
        reports[ex], models = compare(train, test, json.loads(old), flows, json.loads(banks), json.loads(sectors), N)
        save(out / f"{ex}.json", models)
    save(out / "audit.json", {"digest": digest, "reports": reports, "exclusions": exclusions, "flows": FLOW_URL})
    (out / "RESULTS.md").write_text(summary(reports, exclusions), encoding="utf8")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--personal-only", action="store_true", required=True)
    parser.add_argument("--offline", action="store_true")
    audit(parser.parse_args().offline)
