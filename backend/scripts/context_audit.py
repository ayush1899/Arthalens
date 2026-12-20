"""Private, retrospective date holdouts and a separate pending forward snapshot."""

import argparse
import hashlib
import json

from app.ml.context_transfer import FEE, candidates, experiment, select, train_candidates
from app.ml.ranker import panel
from app.ml.stock_transfer import cautious_weights
from scripts.expanded_tejhq import eligible
from scripts.private_equity_fit import load_panels, save
from scripts.private_tejhq import ROOT, fetch
from scripts.signal_audit import HOLDOUT, TRAIN

UNIVERSE = TRAIN + HOLDOUT
FRESH = (
    "ADANIENT",
    "APOLLOTYRE",
    "ATUL",
    "BAJAJFINSV",
    "BAJFINANCE",
    "BEML",
    "BHARATFORG",
    "CASTROLIND",
    "CESC",
    "DLF",
    "EICHERMOT",
    "GRANULES",
    "HINDZINC",
    "INDHOTEL",
    "IRB",
    "JUBLFOOD",
    "MANAPPURAM",
    "OIL",
    "PFC",
    "RECLTD",
    "SHREECEM",
    "TORNTPHARM",
    "UPL",
)
MANIFEST = "temporal_v4.json"


def forward(names, days, x, q, held, test):
    choice = select(x[:-1], q[:-1])
    models = train_candidates(x[:-1], q[:-1])
    p, s = candidates(models, test[-1:])
    allocation = choice["allocation"]
    weights = [1 / len(held)] * len(held) if allocation == "equal" else cautious_weights(s[allocation], FEE)[0].tolist()
    return {
        "as_of": str(days[-1]),
        "last_label": str(days[-2]),
        "train": names,
        "held": held,
        "choice": choice,
        "next_close_up": p[choice["classifier"]][0].tolist(),
        "next_open_weights": weights,
        "outcome": "pending",
        "production_eligible": False,
    }, models


def summary(reports, excluded, pending):
    lines = [
        "# Historical transfer test",
        "",
        "Private TejHQ research. New issuers and earlier windows outside the last evaluation.",
        "Earlier models saw these dates during training. Each comparison here refits only before its window.",
        "Full-history eligibility introduces survivorship bias. Dividends excluded. Net costs are 10 bps per side.",
        "The prior control reruns the previous candidate selection on the old universe using the earlier cutoff.",
    ]
    for ex, r in reports.items():
        choice = r["selection"]
        low, high = r["accuracy_interval"]
        lines.extend(
            [
                "",
                f"## {ex} from {r['entry']} through {r['exit']}",
                "",
                f"Training expanded from {len(r['prior'])} to {len(r['train'])}. Last label {r['last_label']}.",
                f"Held out {', '.join(r['held'])}.",
                f"Selected {choice['classifier']} for direction and {choice['allocation']} for allocation.",
                f"Always up {r['always_up']:.3%}. Paired 95% accuracy change interval "
                f"{100 * low:+.2f} to {100 * high:+.2f} pp across {r['blocks']} blocks.",
                "",
                "| Classifier | Next-close accuracy | Brier |",
                "|---|---:|---:|",
            ]
        )
        for k, v in r["direction"].items():
            lines.append(f"| {k} | {v['accuracy']:.3%} | {v['brier']:.6f} |")
        lines.extend(["", "| Portfolio | Net | Double costs | Drawdown |", "|---|---:|---:|---:|"])
        for k, v in r["portfolios"].items():
            lines.append(
                f"| {k} | {v['net']['return']:.3%} | {v['stress']['return']:.3%} | {v['net']['drawdown']:.3%} |"
            )
    lines.extend(
        [
            "",
            f"Separate forward predictions as of {pending['NSE']['as_of']} await future prices.",
            "",
            "## Exclusions",
            "",
        ]
        + [f"- {k} - {v}" for k, v in excluded.items()]
    )
    return "\n".join(lines) + "\n"


def run(offline):
    symbols = UNIVERSE + FRESH
    if len(set(symbols)) != len(symbols):
        raise ValueError("Repeated issuer")
    if not offline:
        fetch(symbols, MANIFEST)
    excluded = {}
    panels, coverage = load_panels(ROOT, symbols, MANIFEST, excluded)
    digest = hashlib.sha256((ROOT / "raw" / MANIFEST).read_bytes()).hexdigest()
    out = ROOT / "temporal_v4" / digest
    out.mkdir(parents=True, exist_ok=True)
    reports = {}
    pending = {}
    for ex, data in eligible(panels, excluded).items():
        names, days, x, _, quotes = panel({n: data[n] for n in UNIVERSE if n in data})
        held, dates, test, _, prices = panel({n: data[n] for n in FRESH if n in data})
        if days != dates:
            raise ValueError("Date mismatch")
        q = quotes.transpose(1, 0, 2)
        print(ex, len(names), len(held), flush=True)
        reports[ex] = experiment(names, days, x, q, held, test, prices.transpose(1, 0, 2), set(TRAIN) & set(names), ex)
        pending[ex], models = forward(names, days, x, q, held, test)
        pending[ex]["anchor"] = [data[s][-1]["close"] for s in held]
        save(out / f"{ex}_linear.json", [*models[0][:2], models[1]])
        models[0][2].save_model(str(out / f"{ex}_tree.ubj"))
    path = out / "pending.json"
    if path.exists() and json.loads(path.read_bytes()) != pending:
        raise ValueError("Refusing to replace different forward predictions")
    if not path.exists():
        save(path, pending)
    save(
        out / "audit.json",
        {
            "manifest": digest,
            "coverage": coverage,
            "exclusions": excluded,
            "reports": reports,
            "forward_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        },
    )
    (out / "RESULTS.md").write_text(summary(reports, excluded, pending), encoding="utf8")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--personal-only", action="store_true", required=True)
    parser.add_argument("--offline", action="store_true")
    run(parser.parse_args().offline)
