"""Local TejHQ signal research only. Never registered with serving."""

import argparse
import hashlib

from app.ml.signal_transfer import experiment
from scripts.expanded_tejhq import eligible
from scripts.private_equity_fit import load_panels, save
from scripts.private_tejhq import ROOT, fetch
from scripts.transfer_audit import DEVELOPMENT, FRESH

PRIOR = DEVELOPMENT + FRESH
NEW = (
    "ABB",
    "APOLLOHOSP",
    "ARVIND",
    "ASHOKLEY",
    "AUROPHARMA",
    "BALKRISIND",
    "BATAINDIA",
    "BIOCON",
    "BOSCHLTD",
    "BRITANNIA",
    "CHAMBLFERT",
    "CONCOR",
    "COROMANDEL",
    "ESCORTS",
    "EXIDEIND",
    "FEDERALBNK",
    "GLENMARK",
    "GODREJCP",
    "GRASIM",
    "HINDPETRO",
    "IDBI",
    "INDIANB",
    "JINDALSTEL",
    "LICHSGFIN",
    "MRF",
    "NATIONALUM",
    "OFSS",
    "PIDILITIND",
    "RELAXO",
    "SRF",
    "TATACHEM",
    "TATACOMM",
    "TORNTPOWER",
    "TVSMOTOR",
    "UNIONBANK",
    "VOLTAS",
)
TRAIN = PRIOR + NEW[::2]
HOLDOUT = NEW[1::2]
MANIFEST = "signals_v3.json"


def summary(reports, excluded):
    lines = [
        "# Signal transfer on unseen issuers",
        "",
        "Private TejHQ research. Previously studied market dates, complete histories only.",
        "Next-close accuracy and Brier score measure direction. Portfolios use separate 21-session forecasts.",
        "Net price returns charge 10 bps per side including liquidation. Stress doubles the fee. Dividends excluded.",
    ]
    for ex, r in reports.items():
        val = r["validation"]
        low, high = r["accuracy_delta_interval"]
        lines.extend(
            [
                "",
                f"## {ex} from {r['entry']} to {r['exit']}",
                "",
                f"From {len(r['prior'])} to {len(r['train'])} training stocks. Last label {r['last_train_label']}.",
                f"Held out {', '.join(r['test'])}.",
                "",
                f"Validation chose **{val['classifier']}** for direction and **{val['portfolio']}** for allocation.",
                f"Always up accuracy {r['always_up']:.3%}. Paired 95% block interval for selected accuracy minus prior "
                f"({r['blocks']} blocks) runs from {100 * low:+.2f} to {100 * high:+.2f} percentage points.",
                "",
                "| Classifier | Accuracy | Brier |",
                "|---|---:|---:|",
            ]
        )
        for k, v in r["direction"].items():
            lines.append(f"| {k} | {v['accuracy']:.3%} | {v['brier']:.6f} |")
        lines.extend(["", "| Allocation | Net | Stress | Drawdown | Turnover |", "|---|---:|---:|---:|---:|"])
        for k, v in r["portfolios"].items():
            net = v["net"]
            lines.append(
                f"| {k} | {net['return']:.3%} | {v['stress']['return']:.3%} | "
                f"{net['drawdown']:.3%} | {net['turnover']:.2f}x |"
            )
    lines.extend(["", "## Exclusions", ""] + [f"- {k} - {v}" for k, v in excluded.items()])
    return "\n".join(lines) + "\n"


def run(offline):
    universe = PRIOR + NEW
    if len(set(universe)) != len(universe):
        raise ValueError("Repeated issuer")
    if not offline:
        fetch(universe, MANIFEST)
    exclusions = {}
    panels, coverage = load_panels(ROOT, universe, MANIFEST, exclusions)
    digest = hashlib.sha256((ROOT / "raw" / MANIFEST).read_bytes()).hexdigest()
    out = ROOT / "signals_v3" / digest
    out.mkdir(exist_ok=True, parents=True)
    reports = {}
    for ex, data in eligible(panels, exclusions).items():
        train = {s: data[s] for s in TRAIN if s in data}
        test = {s: data[s] for s in HOLDOUT if s in data}
        prior = set(PRIOR) & set(train)
        if len(train) <= len(prior) or len(test) < 3:
            raise ValueError("Insufficient new issuers")
        print(ex, len(prior), len(train), len(test), flush=True)
        reports[ex], models = experiment(train, test, prior, ex)
        save(out / f"{ex}_linear.json", models[:2])
        models[2].save_model(str(out / f"{ex}_tree.ubj"))
    save(out / "audit.json", {"coverage": coverage, "manifest": digest, "exclusions": exclusions, "reports": reports})
    (out / "RESULTS.md").write_text(summary(reports, exclusions), encoding="utf8")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--personal-only", action="store_true", required=True)
    parser.add_argument("--offline", action="store_true")
    run(parser.parse_args().offline)
