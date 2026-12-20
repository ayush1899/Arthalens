"""Personal research only. Compare identical cutoffs with and without event features."""

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

import duckdb
import httpx
import numpy as np
from app.ml.event_transfer import design, events
from app.ml.ranker import panel
from app.ml.signal_transfer import direction, replay, signals
from app.ml.stock_transfer import fit_frozen, predict_frozen
from scripts.expanded_tejhq import eligible
from scripts.pooled_audit import HOLDOUT, TRAIN
from scripts.private_equity_fit import load_panels, save
from scripts.private_tejhq import ROOT, fetch

PRIOR = TRAIN + HOLDOUT
FRESH = (
    "AARTIIND",
    "ABBOTINDIA",
    "APARINDS",
    "ASTRAZEN",
    "BAJAJHIND",
    "BASF",
    "CARBORUNIV",
    "CEATLTD",
    "DCMSHRIRAM",
    "EIDPARRY",
    "ELGIEQUIP",
    "FORTIS",
    "GODREJIND",
    "GSPL",
)
MANIFEST = "events_v6.json"
FLOW_URL = "https://huggingface.co/datasets/tietiy/nse-fii-dii-daily/resolve/refs%2Fconvert%2Fparquet/default/train/0000.parquet"


def read_flows(path):
    data = {}
    for day, kind, net, buy, sell in (
        duckdb.read_parquet(str(path)).project("date,institution,net_buy_cr,buy_value_cr,sell_value_cr").fetchall()
    ):
        row = data.setdefault(date.fromisoformat(str(day)), {})
        if kind not in ("FII", "DII") or kind in row or not np.isfinite(net):
            raise ValueError("Invalid institutional data")
        if None not in (buy, sell) and abs(buy - sell - net) > 0.05:
            raise ValueError("Inconsistent cash flows")
        row[kind] = net
    return {d: (r["FII"], r["DII"]) for d, r in data.items() if len(r) == 2}


def compare(train, test, filings, flows):
    if set(train) & set(test):
        raise ValueError("Overlapping issuers")
    names, days, x, _, quotes = panel(train)
    start = len(days) - 128
    q = quotes.transpose(1, 0, 2)[:start]
    inputs = events(names, days[:start], filings, flows)
    models = {
        "price": fit_frozen(signals(x[:start]), q, start),
        "events": fit_frozen(design(x[:start], inputs), q, start),
    }
    held, calendar, y, _, prices = panel(test)
    if days != calendar:
        raise ValueError("Different dates")
    y = y[start:-2]
    evidence = events(held, days[start:-2], filings, flows)
    p, s = {}, {}
    for key, z in [("price", signals(y)), ("events", design(y, evidence))]:
        p[key], s[key] = predict_frozen(models[key], z)
    actual = prices.transpose(1, 0, 2)[start:]
    metrics, hits = direction(p, actual)
    blocks = (hits["events"].astype(float) - hits["price"]).reshape(6, 21, -1).mean(axis=(1, 2))
    sample = np.random.default_rng(71).choice(blocks, (4000, 6)).mean(axis=1)

    def counts(a):
        return {
            "filing_rows": int(a[:, :, 4].sum()),
            "flow_days": int(a[:, 0, 7].sum()),
            "estimate_rows": int(a[:, :, 9].sum()),
        }

    return {
        "train": names,
        "test": held,
        "last_label": str(days[start - 1]),
        "first_open": str(days[start + 1]),
        "end": str(days[-1]),
        "train_coverage": counts(inputs),
        "test_coverage": counts(evidence),
        "metrics": metrics,
        "interval": np.quantile(sample, [0.025, 0.975]).tolist(),
        "portfolios": replay(s, actual[1:, :, 0], 0.001),
        "production_eligible": False,
    }, models


def summary(reports):
    lines = [
        "# Dated events and market regimes",
        "",
        "Private TejHQ price study with provisional FII/DII figures from tietiy (CC BY 4.0).",
        "Held-out stocks, previously studied dates. Six 21-session price-return periods.",
        "10 bps per side including liquidation. Dividends excluded. Complete histories favor survivors.",
        "Filing coverage is sparse. Seasonal profit changes and analyst estimate surprises are distinct.",
    ]
    for ex, r in reports.items():
        low, high = r["interval"]
        lines.extend(
            [
                "",
                f"## {ex} from {r['first_open']} through {r['end']}",
                "",
                f"Trained on {len(r['train'])} stocks. Last label {r['last_label']}.",
                f"Held out {', '.join(r['test'])}.",
                f"Paired 95% accuracy change interval {low * 100:+.2f} to {high * 100:+.2f} pp.",
                "",
                "| Model | Accuracy | Brier | Net | Double fees | Drawdown |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for k, v in r["portfolios"].items():
            m = r["metrics"].get(k)
            score = f"{m['accuracy']:.3%} | {m['brier']:.6f}" if m else "- | -"
            lines.append(
                f"| {k} | {score} | {v['net']['return']:.3%} | {v['stress']['return']:.3%} | "
                f"{v['net']['drawdown']:.3%} |"
            )
        for group in ["train", "test"]:
            c = r[group + "_coverage"]
            lines.extend(
                [
                    "",
                    f"{group.title()} coverage includes {c['flow_days']} flow dates, "
                    f"{c['filing_rows']} stock-days with results and {c['estimate_rows']} with analyst estimates.",
                ]
            )
    return "\n".join(lines) + "\n"


def run(offline):
    symbols = PRIOR + FRESH
    if len(set(symbols)) != len(symbols):
        raise ValueError("Invalid partition")
    path = ROOT / "flows.parquet"
    if not offline:
        fetch(symbols, MANIFEST)
        r = httpx.get(FLOW_URL, follow_redirects=True, timeout=60)
        r.raise_for_status()
        if not r.content.startswith(b"PAR1"):
            raise ValueError("Missing cash flows")
        path.write_bytes(r.content)
    flows = read_flows(path)
    raw = Path(__file__).with_name("research_filings.json").read_bytes()
    filings = json.loads(raw)
    digest = hashlib.sha256((ROOT / "raw" / MANIFEST).read_bytes() + raw + path.read_bytes()).hexdigest()
    out = ROOT / "events_v6" / digest
    out.mkdir(exist_ok=True, parents=True)
    excluded = {}
    panels, _ = load_panels(ROOT, symbols, MANIFEST, excluded)
    reports = {}
    for ex, data in eligible(panels, excluded).items():
        train = {k: data[k] for k in PRIOR if k in data}
        test = {k: data[k] for k in FRESH if k in data}
        print(ex, len(train), len(test), flush=True)
        reports[ex], models = compare(train, test, filings, flows)
        save(out / f"{ex}.json", models)
    save(out / "audit.json", {"reports": reports, "exclusions": excluded, "flows": FLOW_URL, "digest": digest})
    (out / "RESULTS.md").write_text(summary(reports), encoding="utf8")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--personal-only", action="store_true", required=True)
    parser.add_argument("--offline", action="store_true")
    run(parser.parse_args().offline)
