"""Local TejHQ personal experiments. No publishing or application integration."""

import hashlib
import json
import math
import os
from datetime import date

from app.ml import ranker
from app.ml.equity_baseline import parse_bars, single_stock
from scripts.private_tejhq import ROOT, START, SYMBOLS, TERMS


def load_panels(root, symbols=SYMBOLS, manifest_name="manifest.json", exclusions=None, *, suffix_only=()):
    base = root / "raw"
    manifest = json.loads((base / manifest_name).read_bytes())
    if manifest["terms"] != TERMS or manifest["scope"] != "individual research only":
        raise ValueError("Private scope missing")
    end = date.fromisoformat(manifest["end"])

    def read(key):
        entry = manifest["files"][key]
        path = base / f"{key}-{end}.json"
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError("Changed input")
        return json.loads(raw)

    panels = {}
    details = {}
    for ex, start in START.items():
        panels[ex] = {}
        for name in symbols:
            key = ex + "-" + name
            try:
                rows = parse_bars(ex, name, date.fromisoformat(start), end, read(key))
                if key == "NSE-INFY":
                    old = parse_bars(ex, "INFOSYSTCH", date.fromisoformat(start), end, read("NSE-INFOSYSTCH"))
                    if old[-1]["bar_date"] != date(2011, 6, 28) or rows[0]["bar_date"] != date(2011, 6, 29):
                        raise ValueError("Unexpected ticker transition")
                    rows = old + rows
                if (name not in suffix_only and str(rows[0]["bar_date"]) != start) or rows[-1]["bar_date"] != end:
                    raise ValueError("Incomplete date range for " + key)
                events = read(name)
                if events["meta"]["symbol"] != name or len(events["data"]) != events["meta"]["count"]:
                    raise ValueError("Action feed mismatch")
                adjusted, changes = forward_adjust(rows, events["data"], ex, name)
            except (ValueError, KeyError, ZeroDivisionError) as exc:
                if exclusions is None or name in SYMBOLS:
                    raise
                exclusions[key] = str(exc)
                continue
            panels[ex][name] = adjusted
            details[key] = {
                "first": str(rows[0]["bar_date"]),
                "last": str(end),
                "count": len(rows),
                "adjustments": changes,
            }
    return panels, details


def forward_adjust(rows, events, exchange, symbol):
    changes = {}
    for event in events:
        if event["exchange"] != exchange or event["type"] not in ("bonus", "split"):
            continue
        if any(term in event.get("raw_subject", "").lower() for term in ("debenture", "preference share")):
            continue
        day = event["ex_date"]
        if day <= str(rows[0]["bar_date"]) or day > str(rows[-1]["bar_date"]):
            continue
        if event["symbol"] != symbol or day in changes:
            raise ValueError("Ambiguous corporate action")
        if event["type"] == "bonus":
            factor = 1 + event["ratio_num"] / event["ratio_den"]
        else:
            factor = event["face_value_from"] / event["face_value_to"]
            if "ratio_num" in event and "bonus" in event.get("raw_subject", "").lower():
                factor *= 1 + event["ratio_num"] / event["ratio_den"]
        if not math.isfinite(factor) or factor <= 0:
            raise ValueError("Invalid share factor")
        changes[day] = factor
    result = []
    multiple = 1.0
    applied = 0
    for row in rows:
        day = str(row["bar_date"])
        if day in changes:
            applied += 1
            multiple *= changes[day]
        bar = {
            **row,
            **{k: row[k] * multiple for k in ("open", "high", "low", "close")},
            "volume": row["volume"] / multiple,
        }
        if result and abs(bar["open"] / result[-1]["close"] - 1) > 0.25:
            raise ValueError(f"Unexplained jump {exchange} {symbol} {day}")
        result.append(bar)
    if applied != len(changes):
        raise ValueError("Missing action dates")
    return result, changes


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")
    os.replace(tmp, path)


def fit(root=ROOT):
    panels, coverage = load_panels(root)
    out = root / "personal_models"
    out.mkdir(exist_ok=True)
    report = {
        "scope": "private non-commercial research only",
        "production_eligible": False,
        "terms": TERMS,
        "coverage": coverage,
        "stocks": {},
        "rankers": {},
    }
    for ex, panel in panels.items():
        for name, bars in panel.items():
            key = ex + "-" + name
            blob, metrics = single_stock(bars)
            (out / f"{key}.ubj").write_bytes(blob)
            report["stocks"][key] = metrics
            print(
                key,
                metrics["sessions"],
                round(metrics["accuracy"], 4),
                round(metrics["brier"] - metrics["baseline_brier"], 5),
                flush=True,
            )
        blob, metrics = ranker.train(panel)
        path = out / f"{ex}-rank.ubj"
        path.write_bytes(blob)
        digest = hashlib.sha256(blob).hexdigest()
        model = ranker.load_model(path.read_bytes(), digest, metrics)
        ranker.ranking(panel, model, metrics)
        metrics["sha256"] = digest
        metrics["first_trade"] = str(
            next(b["bar_date"] for b in panel["INFY"] if str(b["bar_date"]) > metrics["test_start"])
        )
        report["rankers"][ex] = metrics
        print(ex, metrics["sessions"], metrics["net_return"], metrics["passed"], flush=True)
    save(root / "evaluation.json", report)


def extended(root=ROOT, exchange=None):
    from app.ml.features_legacy import FeatureMatrix, build_features
    from app.ml.open_audit import audit_matrix
    from app.ml.open_training import train_matrix

    panels, coverage = load_panels(root)
    digest = hashlib.sha256((root / "raw/manifest.json").read_bytes()).hexdigest()
    for ex, panel in panels.items():
        if exchange and ex != exchange:
            continue
        for name, rows in panel.items():
            key = ex + "-" + name
            folder = root / "personal_models" / key
            folder.mkdir(exist_ok=True, parents=True)
            meta = dict(
                coverage[key],
                symbol=name,
                exchange=ex,
                source_manifest=digest,
                terms=TERMS,
                scope="private non-commercial research only",
            )
            matrix = build_features(rows)
            n = len(rows) - 252
            fm = FeatureMatrix(
                [str(d) for d in matrix.dates[-n:]], matrix.rows[-n:], matrix.closes[-n:], matrix.feature_names
            )
            report = train_matrix(key, folder, meta, fm)
            report["audit"] = audit_matrix(folder, report, fm)
            save(folder / "audited.json", report)
            print("Audited", key, flush=True)


def cost_replay(root, ex, panel, metrics):
    import numpy as np

    path = root / "personal_models" / f"{ex}-rank.ubj"
    model = ranker.load_model(path.read_bytes(), metrics["sha256"], metrics)
    _, days, x, y, quotes = ranker.panel(panel)
    cut = days.index(date.fromisoformat(metrics["test_start"]))
    scores = ranker.predict(model, x[cut:-1])
    results = {}
    for bps in (0, 5, 10, 20):
        returns, _ = ranker.replay(scores, quotes[:, cut + 1 :], bps)
        equal = y[cut:].mean(axis=1) - bps / 10000
        results[bps] = {"selected": float(np.prod(1 + returns) - 1), "equal": float(np.prod(1 + equal) - 1)}
    if not math.isclose(results[20]["selected"], metrics["net_return"], abs_tol=1e-8):
        raise ValueError("Rank replay mismatch")
    return results


def summarize(root=ROOT):
    import numpy as np

    panels, coverage = load_panels(root)
    report = json.loads((root / "evaluation.json").read_bytes())
    digest = hashlib.sha256((root / "raw/manifest.json").read_bytes()).hexdigest()
    if report["coverage"] != coverage:
        raise ValueError("Input changed")
    lines = [
        "# Private equity research results",
        "",
        "Personal use only. No commercial deployment or redistribution. [TejHQ terms](https://tejhq.dev/data-terms).",
        "",
        "The five selected stocks survived the period. Returns exclude dividends and do not model all"
        " corporate events. Historical data may include revisions. Splits and bonuses are applied forward"
        " on ex-dates. All comparisons use held-out periods.",
        "",
        "## Intraday ranking simulation",
        "",
        "Each session invests all capital in the highest-ranked stock at the open and exits at the close."
        " The benchmark splits capital equally between the same five stocks. Costs apply every session."
        " Figures are cumulative returns over different test periods.",
        "",
        "| Exchange | First trade | Last trade | Sessions | Cost in bps | Selected | Equal weight |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for ex, panel in panels.items():
        metrics = report["rankers"][ex]
        costs = cost_replay(root, ex, panel, metrics)
        metrics["cost_sensitivity"] = costs
        for fee, c in costs.items():
            lines.append(
                f"| {ex} | {metrics['first_trade']} | {metrics['test_end']} | {metrics['sessions']} | {fee}"
                f" | {c['selected']:.2%} | {c['equal']:.2%} |"
            )
    lines += [
        "",
        "## Individual stocks",
        "",
        "The next-session open-to-close XGBoost models use a 70/30 chronological split. The close-to-close"
        " probability ensemble averages XGBoost, LightGBM and CatBoost with an 80/20 split. Both exclude"
        " one training label at the boundary and use a 252-session warmup. A negative Brier difference"
        " beats the training-period base rate.",
        "",
        "| Stock | First observation | Last observation | Records | Open-to-close accuracy | Brier"
        " difference | Close-to-close accuracy | Brier difference |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    report["close_models"] = {}
    for key, cov in coverage.items():
        audited = json.loads((root / "personal_models" / key / "audited.json").read_bytes())
        if audited["source_manifest"] != digest or not audited["audit"]["artifacts_replayed"]:
            raise ValueError("Audit mismatch")
        report["close_models"][key] = audited
        first = report["stocks"][key]
        ensemble = audited["metrics"]["mean_ensemble"]
        base = audited["metrics"]["base_rate"]
        lines.append(
            f"| {key} | {cov['first']} | {cov['last']} | {cov['count']} | {first['accuracy']:.2%}"
            f" | {first['brier'] - first['baseline_brier']:+.5f} | {ensemble['accuracy']:.2%}"
            f" | {ensemble['brier'] - base['brier']:+.5f} |"
        )
    lines += [
        "",
        "## Additional model checks",
        "",
        "The three-class recurrent models use a 0.5% neutral band. Chronos-2 is a pretrained comparison on"
        " just 12 origins with potential pretraining overlap. The five expanding windows reuse the holdout"
        " region. These tests cannot establish future profitability.",
        "",
        "| Stock | Close test rows | GRU accuracy | LSTM accuracy | TFT 90% coverage | Quantile 90%"
        " coverage | XGBoost Brier wins out of 5 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for key, a in report["close_models"].items():
        models = a["research"]["models"]
        if len(models) != 8 or any(v["status"] != "evaluated" for v in models.values()):
            raise ValueError("Incomplete research suite for " + key)
        lines.append(
            f"| {key} | {a['test_rows']} | {models['gru']['accuracy']:.2%} | {models['lstm']['accuracy']:.2%}"
            f" | {models['tft']['coverage_90']:.2%} | {models['quantile_returns']['coverage_90']:.2%}"
            f" | {a['audit']['xgb_brier_wins']} |"
        )
    for ex in panels:
        runs = [v for v in report["close_models"].values() if v["exchange"] == ex]
        print(
            ex,
            "close ensemble, baseline accuracy",
            *[
                float(np.mean([r["metrics"][name]["accuracy"] for r in runs]))
                for name in ("mean_ensemble", "base_rate")
            ],
            flush=True,
        )
    from app.ml.turnover_research import evaluate

    report["walk_forward"] = {ex: evaluate(panel) for ex, panel in panels.items()}
    lines.extend(
        [
            "",
            "## Cost-aware expanding-window comparison",
            "",
            "These periods were studied before the revisions. Treat them as retrospective tests.",
            "Models pool the five symbols and refit every 21 sessions with past-only validation.",
            "The daily model trades only if its forecast exceeds 20 basis points. The swing model",
            "commits up to one fifth per stock for 21 sessions and charges 10 basis points per side",
            "on traded value. Both leave unused capital in cash at zero interest.",
            "The swing benchmark uses the same fills and holding periods, including final liquidation.",
            "Dividends, taxes beyond the fee assumption and additional slippage are excluded.",
            "",
            "| Exchange | Daily trades | Forced daily | Filtered daily | Swing exit | "
            "Swing | Equal weight | Swing drawdown |",
            "|---|---:|---:|---:|---|---:|---:|---:|",
        ]
    )
    for ex, r in report["walk_forward"].items():
        d, m = r["daily"], r["swing"]
        lines.append(
            f"| {ex} | {d['trades']} / {d['sessions']} | {d['forced']['return']:.2%} "
            f"| {d['net']['return']:.2%} | {m['last_exit']} | {m['net']['return']:.2%} "
            f"| {m['equal']['return']:.2%} | {m['net']['drawdown']:.2%} |"
        )
    lines.extend(
        [
            "",
            "| Exchange | Target | Accuracy | Base rate accuracy | Brier score | Base rate Brier |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for ex, r in report["walk_forward"].items():
        for key in ("open_close", "close_close"):
            stats = r[key]
            lines.append(
                f"| {ex} | {key} | {stats['accuracy']:.2%} | {stats['baseline_accuracy']:.2%} "
                f"| {stats['brier']:.5f} | {stats['baseline_brier']:.5f} |"
            )
    save(root / "full_evaluation.json", report)
    (root / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf8")
