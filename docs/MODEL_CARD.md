> December 2026 · [Application and model diagrams](SYSTEM_GUIDE.md) · [Current results and restart checklist](MONTH_END.md)

# Model Card — Market Direction & Opening-Gap Forecasts

## Overview

- **Name/version:** `xgboost-time-series-calibrated-v2`.
- **Tasks:** classify close-to-close direction and, separately, the next-session
  opening gap (next open versus current close).
- **Horizons:** next session (1d), 5 sessions (5d), 20 sessions (20d).
- **Algorithm:** an open-source XGBoost classifier with time-ordered isotonic calibration;
  walk-forward logistic regression and simple market baselines are used for
  out-of-sample comparison.

## Intended use

Educational research signals and explainability demonstrations. **Not** a
trading system, **not** advice, **not** a profit predictor.

## Inputs (features)

Point-in-time-safe technical features from corporate-action-adjusted bars:
`ret_1, ret_5, ret_10, sma_gap, volatility_20, rsi_14, volume_ratio,
momentum_20`. Features at time *t* use only data up to *t*.

## Output

Calibrated close-to-close probabilities for {down, up, neutral} with a precise definition of
"neutral" (|forward return| ≤ band: 0.5%/1.5%/3.0% for 1d/5d/20d), plus expected
return, a 90% prediction interval, expected volatility, downside risk, bull/base/
bear scenarios, model confidence and a data-quality score.

The daily report separately estimates the next session's opening gap from the
next open versus the previous close. It never substitutes close-to-close
probabilities for opening direction. Gold and silver use USD futures proxies,
not Indian retail or MCX prices.

## Probability definition

"Up" = forward return above +band; "Down" = below −band; "Neutral" = within
±band. Probabilities are model estimates, not guarantees.

## Training & evaluation

- Time-series **walk-forward** validation (expanding window, no shuffling).
- Training labels whose outcomes cross a test boundary are excluded.
- Metrics: Brier score, log loss, directional accuracy, expected calibration
  error, reliability curve.
- **Baselines:** buy-and-hold, no-change, moving-average, historical-frequency.
- Confidence displayed on the 0–10 scale is the top calibrated class
  probability multiplied by ten; it is **not** a historical success rate or an
  accuracy guarantee.

## Deployment rule

A model is deployed (status `approved`) **only if it beats every baseline on
out-of-sample log loss**. On the current DEMO data it does **not**, so the
registry marks all versions `candidate` and the forecast service **abstains**
("Insufficient confidence — no actionable signal"). This is intentional: poor
performance is surfaced, never hidden.

## Abstention

The service abstains when data is stale/incomplete, the instrument is illiquid,
confidence is below threshold, features are out of the training distribution,
sources conflict, or the model does not beat baselines.

## Explainability

TreeSHAP feature attributions decompose raw class margins for the latest sample
and are shown as "primary positive/negative factors". They do not decompose the
isotonic-calibrated probability and are not causal explanations.

## Limitations & ethics

- DEMO data is synthetic; the service abstains on DEMO data and its metrics do
  not transfer to live markets.
- The daily report covers the application's tracked equity/index universe and
  USD gold/silver futures proxies, not every NSE/BSE security or MCX contract.
- Yahoo Finance is an unofficial source whose underlying feed rights and exact
  delay are not verified; provenance marks the licence unknown and delay
  unspecified.
- No guarantee of accuracy or profit; markets are non-stationary.
- Not calibrated for any specific "profit probability".
- Must not be used as sole basis for financial decisions.
