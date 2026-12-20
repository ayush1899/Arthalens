"""Run a reproducible walk-forward backtest from the command line.

Usage:
    python -m app.ml.run_backtest [SYMBOL] [HORIZON] [SEED]
    python -m app.ml.run_backtest RELIANCE 5d 42

Prints model-vs-baseline metrics and a config hash. Re-running with the same
inputs yields identical results (reproducibility is asserted in the test suite).
"""

from __future__ import annotations

import json
import sys
from datetime import date

from app.ml import backtest
from app.ml.features import build_features
from app.providers.registry import get_registry
from app.services.forecast_service import HORIZONS


def main() -> None:
    symbol = sys.argv[1] if len(sys.argv) > 1 else "RELIANCE"
    horizon = sys.argv[2] if len(sys.argv) > 2 else "1d"
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 42
    if horizon not in HORIZONS:
        raise SystemExit(f"horizon must be one of {list(HORIZONS)}")
    cfg = HORIZONS[horizon]

    series = get_registry().historical.get_bars(symbol, end=date.today())
    if not series:
        raise SystemExit(f"No data for {symbol}")
    fm = build_features([b.model_dump() for b in series.bars])
    result = backtest.walk_forward(fm, horizon=cfg["steps"], neutral_band=cfg["neutral_band"], seed=seed)
    result["provenance"] = series.provenance.model_dump(mode="json")
    result["config_hash"] = backtest.config_hash(
        {"symbol": symbol.upper(), "horizon": horizon, "seed": seed, "band": cfg["neutral_band"]}
    )
    result["beats_baselines"] = backtest.beats_baselines(result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
