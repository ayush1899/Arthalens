"""Pure daily bar validation and chronological single-equity evaluation."""

import hashlib
import math
from datetime import date

import numpy as np


def parse_bars(exchange, symbol, start, end, payload):
    meta = payload["meta"]
    if (meta["exchange"], meta["symbol"], meta["from"], meta["to"], meta["count"]) != (
        exchange,
        symbol,
        start.isoformat(),
        end.isoformat(),
        len(payload["data"]),
    ):
        raise ValueError("Mismatched provider response")
    bars = []
    for row in payload["data"]:
        day = date.fromisoformat(row["date"])
        if not start <= day <= end or (bars and bars[-1]["bar_date"] >= day):
            raise ValueError("Invalid dates or duplicate observations")
        o, h, low, c, v = (row[k] for k in ("open", "high", "low", "close", "volume"))
        if (
            not all(math.isfinite(x) for x in [o, h, low, c, v])
            or type(v) is not int
            or v <= 0
            or not (0 < low <= min(o, c) <= max(o, c) <= h)
        ):
            raise ValueError(f"Invalid OHLCV for {exchange} {symbol} {day}")
        bars.append({"bar_date": day, "open": o, "high": h, "low": low, "close": c, "volume": v})
    if not bars:
        raise ValueError("Empty history")
    return bars


def single_stock(bars):
    from xgboost import XGBClassifier

    from app.ml.features import build_features

    if len(bars) < 372:
        raise ValueError("Insufficient daily observations")
    x = np.asarray(build_features(bars).rows[-(len(bars) - 252) :])[:-1]
    y = np.array([int(b["close"] > b["open"]) for b in bars[253:]])
    if not np.isfinite(x).all() or len(x) != len(y):
        raise ValueError("Invalid feature matrix")
    cut = int(0.7 * len(y))
    if len(set(y[: cut - 1])) < 2:
        raise ValueError("Training requires both classes")
    model = XGBClassifier(n_estimators=60, max_depth=3, learning_rate=0.04, n_jobs=1, random_state=42)
    model.fit(x[: cut - 1], y[: cut - 1])
    p = model.predict_proba(x[cut:])[:, 1]
    baseline = float(y[: cut - 1].mean())
    blob = bytes(model.get_booster().save_raw(raw_format="ubj"))
    restored = XGBClassifier(n_jobs=1)
    restored.load_model(bytearray(blob))
    np.testing.assert_allclose(restored.predict_proba(x[cut:])[:, 1], p, atol=1e-6)
    return blob, {
        "target": "next session close above open",
        "sessions": len(p),
        "training_last_target": str(bars[251 + cut]["bar_date"]),
        "test_first_target": str(bars[253 + cut]["bar_date"]),
        "brier": float(np.mean((p - y[cut:]) ** 2)),
        "baseline_brier": float(np.mean((baseline - y[cut:]) ** 2)),
        "accuracy": float(np.mean((p >= 0.5) == y[cut:])),
        "sha256": hashlib.sha256(blob).hexdigest(),
    }
