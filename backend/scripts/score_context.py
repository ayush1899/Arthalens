"""Evaluate a frozen private snapshot only after new prices have arrived."""

import argparse
import hashlib
import json
import re

import numpy as np
from app.ml.context_transfer import FEE, HORIZON
from app.ml.turnover_research import rebalanced
from scripts.context_audit import MANIFEST
from scripts.private_equity_fit import load_panels, save
from scripts.private_tejhq import ROOT, fetch


def score(snapshot, panel):
    names = snapshot["held"]
    days = [str(b["bar_date"]) for b in panel[names[0]]]
    if any([str(b["bar_date"]) for b in panel[n]] != days for n in names):
        raise ValueError("Unaligned dates")
    start = days.index(snapshot["as_of"])
    closes = np.array([panel[n][start]["close"] for n in names])
    if not np.allclose(closes, snapshot["anchor"], rtol=1e-10, atol=0):
        raise ValueError("Revised anchor prices")
    remaining = len(days) - start - 1
    result = {"available_sessions": remaining, "direction": None, "portfolio": None}
    if remaining:
        actual = np.array([panel[n][start + 1]["close"] for n in names]) > closes
        p = np.array(snapshot["next_close_up"])
        result["direction"] = {
            "date": days[start + 1],
            "accuracy": float(((p >= 0.5) == actual).mean()),
            "brier": float(((p - actual) ** 2).mean()),
        }
    if remaining >= HORIZON + 1:
        opens = np.array([[b["open"] for b in panel[n][start + 1 : start + HORIZON + 2]] for n in names]).T
        result["portfolio"] = {
            "entry": days[start + 1],
            "exit": days[start + HORIZON + 1],
            "model": rebalanced(opens, {0: np.asarray(snapshot["next_open_weights"])}, FEE),
            "equal": rebalanced(opens, {0: np.full(len(names), 1 / len(names))}, FEE),
        }
    return result


def run(digest, offline):
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Invalid snapshot")
    folder = ROOT / "temporal_v4" / digest
    audit = json.loads((folder / "audit.json").read_bytes())
    raw = (folder / "pending.json").read_bytes()
    if audit["manifest"] != digest or hashlib.sha256(raw).hexdigest() != audit["forward_sha256"]:
        raise ValueError("Snapshot changed")
    frozen = json.loads(raw)
    names = tuple(sorted({n for s in frozen.values() for n in s["held"]}))
    manifest = MANIFEST if offline else "forward_prices.json"
    if not offline:
        fetch(names, manifest)
    panels, _ = load_panels(ROOT, names, manifest, {})
    result = {k: score(v, panels[k]) for k, v in frozen.items()}
    save(folder / "forward_results.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--personal-only", action="store_true", required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("snapshot")
    args = parser.parse_args()
    run(args.snapshot, args.offline)
