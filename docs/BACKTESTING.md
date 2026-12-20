> December 2026 · [Application and model diagrams](SYSTEM_GUIDE.md) · [Current results and restart checklist](MONTH_END.md)

# Backtesting

The backtester (`app/ml/backtest.py`) performs **walk-forward** validation and
compares the model to baselines. It is deterministic and reproducible.

## Run it

```bash
cd backend
python -m app.ml.run_backtest RELIANCE 5d 42   # SYMBOL HORIZON SEED
```

Output includes per-method metrics, a `config_hash`, and `beats_baselines`.
Re-running with the same inputs yields identical metrics (asserted by
`tests/test_ml_forecast.py::test_walk_forward_reproducible`).

## Methodology & leakage guards

- **Expanding-window, time-ordered splits** — no shuffling, no look-ahead.
- Training rows whose label horizon would peek into the test window are excluded
  (target-leakage guard). The last `horizon` rows have no label and are dropped.
- **Corporate-action-adjusted** prices (adjusted close) are used.
- Features are **point-in-time** by construction (see MODEL_CARD.md).

## Metrics reported

- Probabilistic: Brier score, log loss, expected calibration error, reliability
  curve.
- Directional accuracy (neutral calls excluded).
- For numeric forecasts: MAE/RMSE helpers are available in `app/ml/calibration.py`.

## Baselines (must be beaten OOS)

Buy-and-hold, no-change, moving-average, historical-frequency. A logistic model
is only deployed if it beats all of them on out-of-sample log loss
(`beats_baselines`).

## What is intentionally NOT claimed here

This DEMO backtest runs on **synthetic fixture data**, so results are for
pipeline validation only and must not be read as evidence of live-market edge.
A production backtest additionally requires: transaction costs, slippage,
turnover and liquidity constraints applied to a trading simulation, point-in-time
fundamentals, survivorship-bias-free universes, bootstrap confidence intervals,
and performance broken down by market regime. The engine is structured to add
these; they are listed in KNOWN_LIMITATIONS.md as not yet exercised on real data.

## Reproducibility

Every run records a `config_hash` over `{symbol, horizon, seed, band}` and a
fixed RNG seed; `BacktestRun` rows persist config + results for audit.
