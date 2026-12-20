"""Isolated personal research. Previous holdouts now belong to development only."""

import argparse
import hashlib

from app.ml.stock_transfer import audit_transfer
from scripts.expanded_tejhq import BLIND, CONFIRM, TRAIN, eligible
from scripts.private_equity_fit import load_panels, save
from scripts.private_tejhq import ROOT, fetch

DEVELOPMENT = TRAIN + BLIND + CONFIRM
FRESH = (
    "ACC",
    "AMBUJACEM",
    "BANKBARODA",
    "CANBK",
    "COLPAL",
    "CUMMINSIND",
    "DIVISLAB",
    "HAVELLS",
    "HEROMOTOCO",
    "INDUSINDBK",
    "MOTHERSON",
    "NMDC",
    "PETRONET",
    "SAIL",
    "SIEMENS",
    "VEDL",
)
MANIFEST = "transfer_v2.json"


def write_summary(output, reports, exclusions):
    lines = [
        "# Fresh-issuer transfer audit",
        "",
        "Private research using TejHQ daily data. Historical periods overlap previous experiments.",
        "Next-close classification is separate from 21-session portfolio selection.",
        "Net cumulative price returns include 10 bps per side and liquidation. Dividends excluded.",
        "Complete histories only. Results are subject to survivorship bias.",
    ]
    for ex, report in reports.items():
        control, expanded = (report["results"][k] for k in ("original_size", "expanded"))
        passive = report["equal_weight"]
        cautious = report["cautious"]
        validation = report["validation"]
        choice = "Cost-aware tilt" if validation["enabled"] else "Equal weight"
        gross_gap = expanded["gross"]["return"] - report["equal_gross"]["return"]
        net_gap = expanded["net"]["return"] - passive["return"]
        lines.extend(
            [
                "",
                f"## {ex} from {report['first_fill']} to {report['last_exit']}",
                "",
                f"Training used {len(report['models']['expanded']['symbols'])} stocks. "
                f"Held out {', '.join(report['test_symbols'])}.",
                "",
                f"Direction accuracy moved from {control['accuracy']:.3%} to {expanded['accuracy']:.3%}. "
                f"Always predicting up scored {report['always_up_accuracy']:.3%}.",
                "",
                "| Strategy | Net return | Maximum drawdown | Turnover |",
                "|---|---:|---:|---:|",
            ]
        )
        for label, row in [
            ("20 stocks, original allocation", control["net"]),
            ("Expanded, original allocation", expanded["net"]),
            ("Expanded, cost-aware tilt", cautious["net"]),
            ("Equal weight", passive),
        ]:
            lines.append(f"| {label} | {row['return']:.3%} | {row['drawdown']:.3%} | {row['turnover']:.2f}x |")
        lines.extend(
            [
                "",
                f"Expanded original allocation won {report['positive_active_blocks']} of {expanded['blocks']} "
                f"gross periods. Gross gap {100 * gross_gap:+.3f} pp. Incremental cost effect "
                f"{100 * (net_gap - gross_gap):+.3f} pp.",
                "",
                f"Training validation selected **{choice}** over {validation['blocks']} validation blocks. "
                f"Selected net return was {report['selected_net']['return']:.3%}.",
            ]
        )
    lines.extend(["", "## Exclusions", ""] + [f"- {k} - {v}" for k, v in exclusions.items()])
    (output / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf8")


def run(offline):
    symbols = DEVELOPMENT + FRESH
    if len(set(symbols)) != len(symbols):
        raise ValueError("Duplicate issuer")
    if not offline:
        fetch(symbols, MANIFEST)
    exclusions = {}
    panels, coverage = load_panels(ROOT, symbols, MANIFEST, exclusions)
    digest = hashlib.sha256((ROOT / "raw" / MANIFEST).read_bytes()).hexdigest()
    output = ROOT / "transfer_v2" / digest
    output.mkdir(exist_ok=True, parents=True)
    reports = {}
    for exchange, panel in eligible(panels, exclusions).items():
        train = {s: panel[s] for s in DEVELOPMENT if s in panel}
        test = {s: panel[s] for s in FRESH if s in panel}
        if len(train) <= len(TRAIN) or len(test) < 3:
            raise ValueError("Insufficient training or test coverage")
        reports[exchange] = audit_transfer(train, test, TRAIN, exchange)
        print(exchange, len(train), len(test), flush=True)
    save(
        output / "audit.json", {"manifest": digest, "exclusions": exclusions, "coverage": coverage, "reports": reports}
    )
    write_summary(output, reports, exclusions)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--personal-only", action="store_true", required=True)
    parser.add_argument("--offline", action="store_true")
    run(parser.parse_args().offline)
