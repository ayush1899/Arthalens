"""Frozen multisector comparison on unseen issuers."""

import numpy as np

from app.ml.bank_transfer import banking, financial_features
from app.ml.event_transfer import design, events
from app.ml.ranker import panel
from app.ml.signal_transfer import direction, replay, signals
from app.ml.stock_transfer import fit_frozen, predict_frozen


def compare(train, test, releases, flows, rows, sectors, count, additions=None, defensive=False):
    if set(train) & set(test) or not test:
        raise ValueError("Invalid issuer partition")
    held, calendar, y, _, prices = panel(test)
    window = count + 2
    calendar, y, prices = calendar[-window:], y[-window:], prices[:, -window:]
    names, days, x, _, quotes = panel(train)
    start = len(days) - count - 2
    q = quotes.transpose(1, 0, 2)[:start]
    models = {}
    models["price"] = fit_frozen(signals(x[:start]), q, start)
    z = design(x[:start], events(names, days[:start], releases, flows))
    z = np.concatenate((z, banking(names, days[:start], rows)[0]), axis=2)
    models["previous"] = fit_frozen(z, q, start)
    extra, development = financial_features(names, days[:start], sectors, "sales")
    models["expanded"] = fit_frozen(np.concatenate((z, extra), axis=2), q, start)
    if additions:
        extended, development = financial_features(names, days[:start], sectors + additions, "sales")
        models["updated"] = fit_frozen(np.concatenate((z, extended), axis=2), q, start)
        del extended
    del x, z, extra
    if days[start:] != calendar:
        raise ValueError("Unaligned dates")
    y = y[:-2]
    current, evidence = financial_features(held, calendar[:-2], sectors, "sales")
    z = design(y, events(held, calendar[:-2], releases, flows))
    z = np.concatenate((z, banking(held, calendar[:-2], rows)[0]), axis=2)
    p, s = {}, {}
    for key, matrix in [("previous", z), ("price", signals(y)), ("expanded", np.concatenate((z, current), axis=2))]:
        p[key], s[key] = predict_frozen(models[key], matrix)
    # Fixed before testing. Avoid letting sparse, repeated quarterly values dominate.
    p["blend"] = 0.75 * p["price"] + 0.25 * p["expanded"]
    s["blend"] = 0.75 * s["price"] + 0.25 * s["expanded"]
    for values in (p, s):
        values["control"] = 0.75 * values["price"] + 0.25 * values["previous"]
    if additions:
        current, evidence = financial_features(held, calendar[:-2], sectors + additions, "sales")
        prob, score = predict_frozen(models["updated"], np.concatenate((z, current), axis=2))
        # Hold the original mix fixed to isolate the effect of new earnings rows.
        p["earnings_only_change"] = 0.75 * p["price"] + 0.25 * prob
        s["earnings_only_change"] = 0.75 * s["price"] + 0.25 * score
        p["candidate"] = 0.5 * (prob + p["price"])
        s["candidate"] = 0.5 * (score + s["price"])
    if defensive:
        # Shrink toward recent breadth using only returns known at the decision close.
        from app.ml.features_legacy import FEATURE_NAMES

        up = y[:, :, FEATURE_NAMES.index("ret_1")] > 0
        rate = np.cumsum(up.mean(axis=1)) / np.arange(1, len(up) + 1)
        weight = np.minimum(np.arange(1, len(up) + 1) / 210, 0.1)
        p["defensive"] = p["candidate"] + weight[:, None] * (rate[:, None] - p["candidate"])
    actual = prices.transpose(1, 0, 2)
    metrics, hits = direction(p, actual)
    portfolios = replay(s, actual[1:, :, 0], 0.001)
    exposure = []
    attribution = []
    diff = hits["blend"].astype(float) - hits["control"]
    if additions:
        from app.ml.exposure import risk_replay

        managed, exposure = risk_replay(y, s["candidate"], actual[1:, :, 0], 0.001)
        portfolios.update(managed)
        opens = actual[1:, :, 0]
        for i, fraction in enumerate(exposure):
            first = i * 21
            attribution.append(
                {
                    "entry": str(calendar[first + 1]),
                    "exposure": fraction,
                    "equal_gross": float(np.mean(opens[first + 21] / opens[first] - 1)),
                }
            )
        diff = hits["candidate"].astype(float) - hits["blend"]
    if defensive:
        from app.ml.exposure import half_budget

        portfolios.update(half_budget(y, s["candidate"], actual[1:, :, 0], 0.001))
        diff = hits["defensive"].astype(float) - hits["candidate"]
    blocks = diff.reshape(count // 21, 21, -1).mean(axis=(1, 2))
    boot = np.random.default_rng(721).choice(blocks, (4000, len(blocks))).mean(axis=1)
    return {
        "train": names,
        "held": held,
        "last_label": str(days[start - 1]),
        "decision": str(calendar[0]),
        "entry": str(calendar[1]),
        "exit": str(calendar[-1]),
        "training_quarters": development,
        "test_quarters": evidence,
        "test_forecast_days": int(current[:, :, 3].sum()),
        "direction": metrics,
        "portfolios": portfolios,
        "exposure": exposure,
        "attribution": attribution,
        "accuracy_interval": np.quantile(boot, [0.025, 0.975]).tolist(),
        "production_eligible": False,
    }, models
