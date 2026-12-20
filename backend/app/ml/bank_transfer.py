"""Bank fundamentals, kept separate from industrial revenue and seasonal proxies."""

from datetime import date

import numpy as np

from app.ml.event_transfer import design, events
from app.ml.ranker import panel
from app.ml.signal_transfer import direction, replay, signals
from app.ml.stock_transfer import fit_frozen, predict_frozen

COUNT = 126


def banking(names, days, rows):
    return financial_features(names, days, rows, "nii")


def financial_features(names, days, rows, denominator):
    data = np.zeros((len(days), len(names), 6))
    seen = set()
    coverage = []
    for row in sorted(rows, key=lambda v: v["available_after"]):
        name = row["symbol"]
        period = date.fromisoformat(row["period"])
        after = date.fromisoformat(row["available_after"])
        actual, base = row["pat"], row[denominator]
        if (name, period) in seen or period >= after or not row["results"].startswith("https://"):
            raise ValueError("Inconsistent result")
        seen.add((name, period))
        if base <= 0 or not np.isfinite([actual, base]).all():
            raise ValueError("Invalid financial amounts")
        has = "estimate" in row
        surprise = 0
        if has:
            forecast = date.fromisoformat(row["forecast_day"])
            if not period < forecast < after or not row["preview"].startswith("https://"):
                raise ValueError("Invalid estimate timing")
            estimate = row["estimate"]
            if not np.isfinite(estimate):
                raise ValueError("Invalid estimate")
            # Bound small-denominator effects for companies with near-zero profits.
            surprise = (actual - estimate) / max(abs(estimate), 0.05 * base)
        if name not in names:
            continue
        pos = names.index(name)
        used = False
        for i, day in enumerate(days):
            age = (day - after).days
            if 0 < age <= 100:
                used = True
                data[i, pos] = [
                    1,
                    actual / base,
                    np.log1p(base),
                    int(has),
                    np.clip(surprise, -1, 1),
                    np.exp(-age / 30) * np.clip(surprise, -1, 1),
                ]
        if used:
            coverage.append([name, row["period"], has])
    return data, coverage


def compare(train, test, prior, releases, flows, rows):
    if set(train) & set(test) or not set(prior) < set(train):
        raise ValueError("Invalid issuer partition")
    names, days, x, _, quotes = panel(train)
    start = len(days) - COUNT - 2
    q = quotes.transpose(1, 0, 2)[:start]
    ids = [i for i, n in enumerate(names) if n in prior]
    baseline = design(x[:start, ids], events([names[i] for i in ids], days[:start], releases, flows))
    models = {"previous": fit_frozen(baseline, q[:, ids], start)}
    del baseline
    models["price"] = fit_frozen(signals(x[:start]), q, start)
    z = design(x[:start], events(names, days[:start], releases, flows))
    bank, development = banking(names, days[:start], rows)
    models["augmented"] = fit_frozen(np.concatenate((z, bank), axis=2), q, start)
    del x, z, bank
    held, calendar, y, _, prices = panel(test)
    if days[start:] != calendar:
        raise ValueError("Unaligned dates")
    y = y[:-2]
    current, evidence = banking(held, calendar[:-2], rows)
    z = design(y, events(held, calendar[:-2], releases, flows))
    p, s = {}, {}
    for key, matrix in [("previous", z), ("price", signals(y)), ("augmented", np.concatenate((z, current), axis=2))]:
        p[key], s[key] = predict_frozen(models[key], matrix)
    # Fixed before testing. Avoid letting sparse, repeated quarterly values dominate.
    p["blend"] = 0.75 * p["price"] + 0.25 * p["augmented"]
    s["blend"] = 0.75 * s["price"] + 0.25 * s["augmented"]
    actual = prices.transpose(1, 0, 2)
    metrics, hits = direction(p, actual)
    diff = hits["blend"].astype(float) - hits["previous"]
    blocks = diff.reshape(6, 21, -1).mean(axis=(1, 2))
    boot = np.random.default_rng(721).choice(blocks, (4000, 6)).mean(axis=1)
    return {
        "train": names,
        "prior": sorted(prior),
        "held": held,
        "last_label": str(days[start - 1]),
        "decision": str(calendar[0]),
        "entry": str(calendar[1]),
        "exit": str(calendar[-1]),
        "training_quarters": development,
        "test_quarters": evidence,
        "test_forecast_days": int(current[:, :, 3].sum()),
        "direction": metrics,
        "portfolios": replay(s, actual[1:, :, 0], 0.001),
        "accuracy_interval": np.quantile(boot, [0.025, 0.975]).tolist(),
        "production_eligible": False,
    }, models
