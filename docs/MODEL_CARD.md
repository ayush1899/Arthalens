# Model Card — Direction Classifier

## Overview

- **Name/version:** `logreg-softmax-v1`.
- **Task:** classify the close-to-close return direction (down / up / neutral)
  over a horizon.
- **Horizons:** next session (1d), 5 sessions (5d), 20 sessions (20d).
- **Algorithm:** multinomial logistic regression (softmax) with L2, implemented
  in pure Python (`app/ml/logreg.py`) for portability and determinism.

## Intended use

Educational research signals and explainability demonstrations. **Not** a
trading system, **not** advice, **not** a profit predictor.

## Inputs (features)

Point-in-time-safe technical features from corporate-action-adjusted bars:
`ret_1, ret_5, ret_10, sma_gap, volatility_20, rsi_14, volume_ratio,
momentum_20`. Features at time *t* use only data up to *t*.

## Output

Calibrated probabilities for {down, up, neutral} with a precise definition of
"neutral" (|forward return| ≤ band: 0.5%/1.5%/3.0% for 1d/5d/20d), plus expected
return, a 90% prediction interval, expected volatility, downside risk, bull/base/
bear scenarios, model confidence and a data-quality score.

## Probability definition

"Up" = forward return above +band; "Down" = below −band; "Neutral" = within
±band. Probabilities are model estimates, not guarantees.

## Training & evaluation

- Time-series **walk-forward** validation (expanding window, no shuffling).
- The last `horizon` rows of each training window are dropped (label leakage
  guard).
- Metrics: Brier score, log loss, directional accuracy, expected calibration
  error, reliability curve.
- **Baselines:** buy-and-hold, no-change, moving-average, historical-frequency.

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

Linear feature attributions (coefficient × standardized value) are shown as
"primary positive/negative factors". **Attribution shows association, not
causation.** SHAP or similar can be substituted without changing the contract.

## Limitations & ethics

- DEMO data is synthetic; metrics do not transfer to live markets.
- No guarantee of accuracy or profit; markets are non-stationary.
- Not calibrated for any specific "profit probability".
- Must not be used as sole basis for financial decisions.
