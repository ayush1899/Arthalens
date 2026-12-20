"""Private research with a fixed, exchange-disjoint development/test partition."""

import argparse
import hashlib

from app.ml.pooled_transfer import run
from app.ml.ranker import panel
from scripts.context_audit import FRESH, UNIVERSE
from scripts.expanded_tejhq import eligible
from scripts.private_equity_fit import load_panels, save
from scripts.private_tejhq import ROOT, fetch

TRAIN = UNIVERSE + FRESH
HOLDOUT = (
    "AIAENG",
    "AJANTPHARM",
    "ALKYLAMINE",
    "ASTRAL",
    "BAJAJHLDNG",
    "BALRAMCHIN",
    "BIRLACORPN",
    "BLUESTARCO",
    "CHOLAFIN",
    "DEEPAKNTR",
    "EMAMILTD",
    "FINPIPE",
    "HINDCOPPER",
    "IGL",
    "KAJARIACER",
    "M&MFIN",
    "MPHASIS",
    "NATCOPHARM",
    "NAVINFLUOR",
    "SUNTV",
    "TECHM",
    "UBL",
    "VGUARD",
)
MANIFEST = "pooled_v5.json"


def persist(out, name, model):
    base, rank = model
    save(out / f"{name}.json", [base[0], base[1], rank])
    base[2].save_model(str(out / f"{name}.ubj"))


def summary(reports, excluded):
    lines = [
        "# New-issuer backtest",
        "",
        "Personal research only. Historical dates overlap prior work. Complete histories favor survivors.",
        "Next-close predictions and 21-session portfolios have separate objectives.",
        "Net cumulative price returns include 10 bps per side and liquidation. Dividends are excluded.",
    ]
    for ex, r in reports.items():
        choice = r["validation"]
        lo, hi = r["interval"]
        lines.extend(
            [
                "",
                f"## {ex} from {r['entry']} through {r['end']}",
                "",
                f"Training expanded from {len(r['prior'])} to {len(r['training'])}. Last label {r['last_label']}.",
                f"Held out {', '.join(r['held'])}.",
                f"Selected {choice['classifier']} for direction and {choice['allocation']} for allocation.",
                f"Always up {r['always_up']:.3%}. Paired 95% accuracy change interval "
                f"{lo * 100:+.2f} to {hi * 100:+.2f} pp over {r['blocks']} blocks.",
                "",
                "| Classifier | Accuracy | Brier |",
                "|---|---:|---:|",
            ]
        )
        for k, v in r["direction"].items():
            lines.append(f"| {k} | {v['accuracy']:.3%} | {v['brier']:.6f} |")
        lines.extend(["", "| Allocation | Gross | Net | Double cost | Drawdown |", "|---|---:|---:|---:|---:|"])
        for k, v in r["portfolios"].items():
            lines.append(
                f"| {k} | {v['gross']['return']:.3%} | {v['net']['return']:.3%} | "
                f"{v['stress']['return']:.3%} | {v['net']['drawdown']:.3%} |"
            )
    lines.extend(["", "## Exclusions", ""] + [f"- {k} - {v}" for k, v in excluded.items()])
    return "\n".join(lines) + "\n"


def audit(offline):
    symbols = TRAIN + HOLDOUT
    if len(set(symbols)) != len(symbols):
        raise ValueError("Duplicate issuer")
    if not offline:
        fetch(symbols, MANIFEST)
    excluded = {}
    panels, coverage = load_panels(ROOT, symbols, MANIFEST, excluded)
    clean = eligible(panels, excluded)
    digest = hashlib.sha256((ROOT / "raw" / MANIFEST).read_bytes()).hexdigest()
    out = ROOT / "pooled_v5" / digest
    out.mkdir(exist_ok=True, parents=True)
    reports = {}
    source = None
    for ex in ("NSE", "BSE"):
        data = clean[ex]
        names, days, x, _, q = panel({n: data[n] for n in TRAIN if n in data})
        held, dates, test, _, prices = panel({n: data[n] for n in HOLDOUT if n in data})
        if dates != days:
            raise ValueError("Calendar mismatch")
        print(ex, len(names), len(held), flush=True)
        reports[ex], model, inner = run(
            names,
            days,
            x,
            q.transpose(1, 0, 2),
            set(UNIVERSE) & set(names),
            held,
            test,
            prices.transpose(1, 0, 2),
            ex,
            source,
        )
        persist(out, ex, model[0])
        save(out / f"{ex}_risk.json", model[1])
        if ex == "NSE":
            source = inner
            persist(out, "donor", source["model"])
    save(out / "audit.json", {"reports": reports, "coverage": coverage, "manifest": digest, "exclusions": excluded})
    (out / "RESULTS.md").write_text(summary(reports, excluded), encoding="utf8")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--personal-only", action="store_true", required=True)
    parser.add_argument("--offline", action="store_true")
    audit(parser.parse_args().offline)
