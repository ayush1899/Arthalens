"""Private later-date study. Never silently substitute previously viewed dates."""

import argparse
import json
from datetime import date
from pathlib import Path

from scripts.sector_audit import MANIFEST, OLD, ROOT, TRAIN, compare, eligible, load_panels, read_flows, save, summary

SEEN = date(2026, 12, 18)
COUNT = 42
HOLD = [
    "TCS",
    "INFY",
    "WIPRO",
    "HCLTECH",
    "LT",
    "ITC",
    "RELIANCE",
    "SBIN",
    "HDFCBANK",
    "ICICIBANK",
    "AXISBANK",
    "KOTAKBANK",
    "ASIANPAINT",
    "MARUTI",
    "SUNPHARMA",
    "NTPC",
    "POWERGRID",
    "TITAN",
    "ONGC",
    "HINDUNILVR",
]


def window(days, replay):
    if len(days) < 372 or days != sorted(set(days)):
        raise ValueError("Invalid calendar")
    if not replay and days[-COUNT - 2] <= SEEN:
        raise ValueError("Need 44 unseen sessions after 2026-12-18 including decision and final exit")
    return days[-COUNT - 2]


def run(replay, manifest=MANIFEST):
    def read(name):
        return json.loads(Path(__file__).with_name(name + ".json").read_bytes())

    excluded = {}
    if Path(manifest).name != manifest or not manifest.endswith(".json"):
        raise ValueError("Expected a local raw manifest name")
    data, _ = load_panels(ROOT, TRAIN + OLD, manifest, excluded)
    previous = max(
        [SEEN, *(date.fromisoformat(p.name) for p in (ROOT / "later_v10" / "forward").glob("????-??-??") if p.is_dir())]
    )
    flows = read_flows(ROOT / "flows.parquet")
    reports = {}
    models = {}
    panels = eligible(data, excluded)
    common = sorted(set(HOLD).intersection(*panels.values()))
    if not {r["symbol"] for r in read("september_results")} <= set(common):
        raise ValueError("Missing matched issuer")
    for ex, bars in panels.items():
        days = [b["bar_date"] for b in bars["INFY"]]
        decision = window(days, replay)
        if not replay and decision <= previous:
            raise ValueError("Overlap with previous forward evaluation")
        print(ex, decision, days[-1], len(common), flush=True)
        train = {k: v for k, v in bars.items() if k not in HOLD}
        test = {k: bars[k][-372:] for k in common}
        reports[ex], models[ex] = compare(
            train,
            test,
            read("research_filings"),
            flows,
            read("bank_results"),
            read("sector_results") + read("earnings_v9"),
            COUNT,
            read("september_results"),
            defensive=True,
        )
    if len({(r["decision"], r["exit"]) for r in reports.values()}) != 1:
        raise ValueError("Exchange boundaries differ")
    mode = "replay" if replay else "forward"
    out = ROOT / "later_v10" / mode / str(days[-1])
    out.mkdir(parents=True, exist_ok=replay)
    for ex, m in models.items():
        save(out / f"{ex}.json", m)
    save(out / "audit.json", {"reports": reports, "mode": mode, "excluded": excluded})
    (out / "RESULTS.md").write_text(summary(reports, excluded), encoding="utf8")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--personal-only", action="store_true", required=True)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--manifest", default=MANIFEST)
    args = parser.parse_args()
    run(args.replay, args.manifest)
