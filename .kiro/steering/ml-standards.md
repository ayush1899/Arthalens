# Machine Learning Standards & Best Practices

## 1. Data Integrity

### Point-in-Time Safety
- **Golden Rule:** Features at time t use only data available up to time t
- **Implementation:** Explicit lookback windows, never forward-fill
- **Testing:** Every model must pass data-leakage test with known outcomes
- **Review:** Every feature addition reviewed for temporal correctness

### Validation Strategy
- **Training:** Use data up to month N
- **Validation:** Use data from month N+1
- **Test:** Use data from month N+2 (never touched during training)
- **Walk-forward:** Repeat with shifting windows
- **No cherry-picking:** Report results on ALL test periods

### Backtesting Realism
- **Costs included:** Brokerage, STT, exchange fees, slippage
- **Execution:** Assume market order at close (or open next day)
- **Partial fills:** Handle with realistic liquidity
- **Corporate actions:** Split/dividend adjusted
- **Holidays:** No trading on exchange holidays
- **Latency:** Assume 1-tick delay minimum

## 2. Model Development

### Baseline First
- **Always start with:** Buy & hold, moving average crossover, random classifier
- **Never deploy:** A complex model that doesn't beat the baseline
- **Comparison:** Report performance vs baseline on same test set
- **Transparency:** Show baseline results in every report

### Model Selection Criteria
1. Must beat baseline on out-of-sample data (walk-forward)
2. Must show consistent performance across market regimes
3. Probabilities must be calibrated (Brier score <0.1)
4. Must have explainable features
5. No model selection based on training accuracy
6. No model selection based on single test period

### Training Guidelines
- **Minimum data:** 500+ samples for training
- **Feature count:** Start with <20, add only if improves test performance
- **Hyperparameter tuning:** Use cross-validation on training set only
- **Early stopping:** Use validation set only
- **Final evaluation:** Use separate test set (never touched)

### Model Confidence
- **Never report:** A single point probability
- **Always include:** Uncertainty bands, confidence intervals
- **Document:** Historical accuracy of this model on similar setups
- **Calibration:** Show calibration curves with error bars
- **Abstention:** Return "INSUFFICIENT_CONFIDENCE" when unsure

## 3. Feature Engineering

### Feature Generation Rules
- **Reproducibility:** Given same input data, features are identical
- **Documentation:** Every feature has a name, formula, interpretation
- **Versioning:** Features change → version number increments
- **Leakage detection:** Test that feature at time t doesn't use data from time t+1
- **Outlier handling:** Define and document outlier treatment
- **Scaling:** Document any normalization/scaling applied

### Feature Testing
```python
def test_feature_leakage():
    """Verify features don't use future data."""
    for t in range(lookback, len(data)):
        feature_t = compute_features(data[:t+1])
        assert feature_t uses only data[:t+1]

def test_feature_reproducibility():
    """Verify features are deterministic."""
    features_1 = compute_features(data)
    features_2 = compute_features(data)
    assert np.allclose(features_1, features_2)

def test_no_missing_values():
    """Verify no NaN in production features."""
    features = compute_features(data)
    assert not np.any(np.isnan(features))
```

### Feature Importance
- **Calculate:** Permutation importance on test set
- **Report:** Top 10 features with p-values
- **Monitor:** Track importance changes (potential drift)
- **Remove:** Low-importance features after documentation

## 4. Probability Calibration

### Calibration Requirement
- **Target:** Brier score <0.1
- **Definition:** When model says 70%, outcome is positive ~70% of time
- **Measurement:** Calibration curve, reliability diagram
- **Methods:** Platt scaling, isotonic regression, temperature scaling
- **Validation:** Always calibrate on separate calibration set

### Calibration Metrics
```
Brier Score = mean((predicted_prob - actual_binary)^2)
  < 0.1  = well calibrated
  < 0.2  = acceptable
  > 0.25 = needs work

Expected Calibration Error (ECE)
  = sum(|predicted_prob - empirical_freq|) / num_bins
  < 0.05 = excellent
  < 0.1  = good
  > 0.15 = needs work
```

## 5. Backtesting Validation

### Mandatory Checks
```python
# 1. No future information
def has_data_leakage():
    for t in range(lookback, len(data)):
        prediction_at_t = model.predict(data[:t+1])
        market_at_t_plus_1 = data[t+1]
        if prediction_at_t uses market_at_t_plus_1:
            return True
    return False

# 2. Walk-forward validation
def walk_forward_validation(data, retrain_freq=252):
    results = []
    for train_end in range(lookback, len(data), retrain_freq):
        test_end = min(train_end + retrain_freq, len(data))
        train_data = data[:train_end]
        test_data = data[train_end:test_end]
        
        model = train_model(train_data)
        pred = model.predict(test_data)
        accuracy = compute_accuracy(pred, test_data)
        results.append(accuracy)
    return results

# 3. Realistic costs
def backtest_with_costs():
    gross_pnl = ...
    costs = {
        'brokerage': 0.0003,
        'stt': 0.001,
        'slippage': 0.0005,
    }
    net_pnl = gross_pnl * (1 - sum(costs.values()))
    return net_pnl

# 4. Performance metrics
def evaluate_backtest():
    return {
        'directional_accuracy': accuracy,
        'sharpe_ratio': sharpe,
        'max_drawdown': mdd,
        'win_rate': wins / total,
        'return_ratio': avg_win / abs(avg_loss),
        'sample_count': total_trades,
    }
```

## 6. Model Drift Detection

### Drift Types
1. **Data drift:** Input features have changed distribution
2. **Concept drift:** Relationship between features and target changed
3. **Prediction drift:** Model predictions have changed distribution
4. **Covariate shift:** Feature distributions changed but relationship same

### Detection Strategy
- **Statistical tests:** KS test, Wasserstein distance, MMD
- **Performance monitoring:** Track accuracy over time windows
- **Feature drift:** Monitor feature statistics
- **Threshold:** Alert if any metric deviates >2 standard deviations

### Response to Drift
1. **Monitor:** Collect performance metrics
2. **Detect:** Automated detection triggers alert
3. **Investigate:** Analyze root cause
4. **Retrain:** Train candidate model on recent data
5. **Compare:** Evaluate candidate vs production
6. **Promote:** Only if improvement statistically significant
7. **Rollback:** Return to previous model if performance degrades

## 7. Model Registry & Versioning

### Model Metadata
Every model must include:
```python
{
    'model_id': 'eod_direction_1d_v5',
    'algorithm': 'xgboost',
    'task': 'direction',
    'horizon': '1d',
    'features': ['ret_1', 'rsi_14', 'sma_gap', ...],
    'training_window': {'start': '2023-01-01', 'end': '2023-12-31'},
    'validation_window': {'start': '2024-01-01', 'end': '2024-03-31'},
    'test_window': {'start': '2024-04-01', 'end': '2024-06-30'},
    'accuracy': 0.567,
    'roc_auc': 0.608,
    'sharpe_ratio': 0.42,
    'beats_baseline': True,
    'training_date': '2024-07-01',
    'trained_by': 'ml_pipeline_v2',
    'approved_by': None,
    'approved_date': None,
    'status': 'candidate',
}
```

### Version Control
- **Tag releases:** `v1`, `v2`, `v3` (never reuse)
- **Archive artifacts:** Save every model, never overwrite
- **Keep history:** Can roll back to any previous version
- **Approval trail:** Document who approved, when, why

## 8. Explanation & Transparency

### SHAP Values
- **For every significant prediction:** Calculate SHAP values
- **Visualize:** Force plot, dependence plot, summary plot
- **Explain:** Top contributing features in English
- **Limitations:** Document model limitations

### Prediction Explanation
```python
Explanation = {
    'signal': 'bullish',
    'confidence': 0.68,
    'supporting_factors': [
        {'feature': 'RSI > 70', 'contribution': +0.15},
        {'feature': 'Above 20-day SMA', 'contribution': +0.12},
    ],
    'opposing_factors': [
        {'feature': 'Overbought conditions', 'contribution': -0.08},
    ],
    'similar_historical': [
        {'date': '2024-01-15', 'outcome': 'correct', 'return': 0.034},
    ],
    'model_agreement': '12/15 bullish',
    'historical_accuracy': 0.62,
    'invalidation_conditions': [
        'Close below 20-day SMA',
        'RSI drops below 50',
    ],
}
```

## 9. Code Quality

### Standards
- **Type hints:** 100% coverage with mypy strict mode
- **Docstrings:** Every function documented
- **Tests:** ≥90% coverage for critical paths
- **Linting:** 0 errors with Ruff
- **Review:** 2 eyes on all model code

### ML Code Structure
```
app/ml/
├── __init__.py
├── features/
│   ├── __init__.py
│   ├── technical.py      # Technical indicators
│   ├── fundamental.py    # Company metrics
│   ├── macro.py          # Macro indicators
│   └── builder.py        # Feature construction
├── models/
│   ├── __init__.py
│   ├── baselines.py      # Simple baselines
│   ├── ensemble.py       # Ensemble methods
│   ├── lgb_model.py      # LightGBM
│   ├── lstm_model.py     # LSTM
│   └── ensemble.py
├── training/
│   ├── __init__.py
│   ├── pipeline.py       # Training orchestration
│   ├── validation.py     # Walk-forward logic
│   └── calibration.py    # Probability calibration
├── evaluation/
│   ├── __init__.py
│   ├── metrics.py        # Evaluation metrics
│   ├── backtest.py       # Backtesting engine
│   └── drift.py          # Drift detection
└── tests/
    ├── test_features.py
    ├── test_leakage.py
    ├── test_models.py
    └── test_backtest.py
```

## 10. Performance Benchmarking

### Metrics to Report
- **Classification:**
  - Directional accuracy
  - Balanced accuracy
  - ROC-AUC, PR-AUC
  - F1 score, precision, recall
  - Brier score, log loss
  
- **Financial:**
  - Net return (after costs)
  - Sharpe ratio
  - Sortino ratio
  - Calmar ratio
  - Maximum drawdown
  - Win rate
  - Profit factor
  
- **Calibration:**
  - Brier score
  - Expected calibration error
  - Calibration curve R²

### Benchmark Comparisons
Report ALL models tested:
- Baseline models (buy-hold, SMA crossover, random)
- Previous champion model
- Current candidate model
- Alternative models tested

### Documentation
Every model must include a "Model Card" with:
- Problem statement
- Training data
- Evaluation data
- Intended use
- Performance metrics
- Limitations
- Known issues
- Ethical considerations
- Recommendation

