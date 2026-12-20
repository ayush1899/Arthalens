# ArthaLens Technical Design

## 1. Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                       Users (Web/API)                        │
└───────────────────────────┬─────────────────────────────────┘
                            │
        ┌───────────────────┼───────────────────┐
        ▼                   ▼                   ▼
    ┌────────┐          ┌────────┐          ┌────────┐
    │Frontend │          │  API   │          │Workers │
    │  SPA   │          │FastAPI │          │ Celery │
    │React   │          │        │          │        │
    └────┬───┘          └───┬────┘          └────┬───┘
         │                  │                    │
         └──────────────────┼────────────────────┘
                            │
        ┌───────────────────┼───────────────────┐
        ▼                   ▼                   ▼
    ┌─────────┐         ┌─────────┐         ┌──────────┐
    │PostgreSQL│         │  Redis  │         │TimescaleDB│
    │SQLAlchemy│         │ Cache   │         │Time-series│
    └─────────┘         └─────────┘         └──────────┘
        │                   │
        └───────────────────┼───────────────────┐
                            │                   │
        ┌───────────────────┼──────────────┐    │
        ▼                   ▼              ▼    ▼
    ┌────────────┐    ┌──────────┐   ┌────────────────┐
    │  Services  │    │Providers │   │ML Models/      │
    │            │    │Registry  │   │Backtesting     │
    │Auth/ML/    │    │          │   │                │
    │Portfolio   │    │Market    │   │Training jobs   │
    │News        │    │News      │   │Inference       │
    │Risk        │    │Macro     │   │Evaluation      │
    └────────────┘    └──────────┘   └────────────────┘
```

## 2. Self-Learning System Architecture

### Prediction Lifecycle

```
┌──────────────────┐
│ Generate         │
│ Predictions      │
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────┐
│ Store Prediction with:       │
│  - Signal (bullish/bearish)  │
│  - Probabilities             │
│  - Price targets             │
│  - Feature snapshot          │
│  - Model version             │
│  - Timestamp                 │
│  - Horizon                   │
└────────┬─────────────────────┘
         │
         ▼ Wait for horizon expiry
┌──────────────────────────────┐
│ Retrieve Actual Outcome:     │
│  - Market price at horizon   │
│  - Actual direction          │
│  - Actual return             │
└────────┬─────────────────────┘
         │
         ▼
┌──────────────────────────────┐
│ Evaluate Prediction:         │
│  - Directional accuracy      │
│  - Probability calibration   │
│  - Return prediction error   │
│  - Signal performance        │
└────────┬─────────────────────┘
         │
         ▼
┌──────────────────────────────┐
│ Update Model Metrics:        │
│  - Win rate                  │
│  - Sharpe ratio              │
│  - Drawdown                  │
│  - Drift status              │
└────────┬─────────────────────┘
         │
         ▼
┌──────────────────────────────┐
│ Trigger Model Actions:       │
│  - Retrain if drift detected │
│  - Evaluate candidates       │
│  - Promote if improvement    │
│  - Rollback if degradation   │
└──────────────────────────────┘
```

## 3. Machine Learning Pipeline

### Model Registry

```
ModelDefinition (task, horizon)
  ├── ModelVersion (candidate/approved/retired)
  │   ├── ModelMetric (accuracy, calibration, etc.)
  │   ├── TrainingConfig (window, features, hyperparams)
  │   └── ArtifactPath (model file location)
  └── InferenceCache (precomputed predictions)

Forecast
  ├── Instrument
  ├── ModelVersion
  ├── Signal
  ├── Probabilities
  ├── PriceTarget
  └── Outcome (after horizon expiry)
```

### Training Pipeline

```
1. FeatureEngine
   - Point-in-time-safe feature generation
   - 100+ technical indicators
   - Fundamental features
   - Macroeconomic features
   - Derivative metrics

2. DataPreprocessing
   - Handle missing values
   - Scale/normalize
   - Remove outliers
   - Balance classes

3. ModelTraining
   - Multiple algorithms
   - Cross-validation
   - Hyperparameter optimization (Optuna)
   - Baseline comparison

4. Calibration
   - Platt scaling
   - Isotonic regression
   - Brier score optimization

5. Evaluation
   - Directional accuracy
   - Probability calibration
   - ROC-AUC, PR-AUC
   - Walk-forward validation

6. Comparison
   - Champion vs Candidate
   - Out-of-sample only
   - Minimum 100 predictions

7. Promotion
   - Only if beats baseline + champion
   - Automatic deployment
   - Shadow model testing
   - Rollback if issues

8. Monitoring
   - Live performance tracking
   - Drift detection
   - Triggered retraining
```

## 4. Database Schema

### Core Tables

```sql
-- Instruments
instruments
  ├── id (PK)
  ├── symbol (NSE/BSE)
  ├── isin
  ├── sector
  ├── market_cap
  └── ...

-- Forecasts
forecasts
  ├── id (PK)
  ├── instrument_id (FK)
  ├── model_version_id (FK)
  ├── horizon
  ├── signal (bullish/bearish/neutral/abstain)
  ├── prob_up, prob_down, prob_neutral
  ├── price_target_low, price_target_high
  ├── feature_snapshot (JSON)
  ├── created_at
  ├── expiry_at
  └── ...

-- Outcomes
forecast_outcomes
  ├── id (PK)
  ├── forecast_id (FK)
  ├── actual_price
  ├── actual_direction
  ├── actual_return
  ├── evaluation_at
  ├── correct (boolean)
  └── ...

-- Models
model_definitions
  ├── id (PK)
  ├── key (unique: "eod_direction_1d")
  ├── task (direction/return/volatility)
  ├── horizon
  └── versions (relationship)

model_versions
  ├── id (PK)
  ├── definition_id (FK)
  ├── version ("v1", "v2", ...)
  ├── algorithm ("logistic_regression", "xgboost", ...)
  ├── status (candidate/approved/retired)
  ├── artifact_path
  ├── feature_list (JSON)
  ├── hyperparams (JSON)
  └── metrics (relationship)

-- Metrics
model_metrics
  ├── id (PK)
  ├── model_version_id (FK)
  ├── metric_name ("directional_accuracy", ...)
  ├── metric_value
  ├── sample_count
  ├── evaluated_at
  └── ...

-- Time series data
market_quotes
  ├── id (PK)
  ├── instrument_id (FK)
  ├── timestamp (UTC)
  ├── open, high, low, close
  ├── volume
  ├── provenance (JSON)
  └── ...

news_articles
  ├── id (PK)
  ├── headline
  ├── source
  ├── url
  ├── published_at
  ├── sentiment
  ├── entities (JSON)
  ├── verified
  └── ...
```

## 5. API Endpoints

### Forecasts
```
GET  /api/forecasts/latest/{instrument_id}
GET  /api/forecasts/{forecast_id}
GET  /api/forecasts/history/{instrument_id}
POST /api/forecasts/manual-eval
GET  /api/forecasts/performance
GET  /api/forecasts/calibration
```

### Models
```
GET  /api/models
GET  /api/models/{model_id}
GET  /api/models/{model_id}/versions
POST /api/models/{model_id}/train
GET  /api/models/{model_id}/metrics
POST /api/models/{model_id}/promote
```

### Market Data
```
GET  /api/instruments/{symbol}
GET  /api/instruments/search
GET  /api/quotes/{instrument_id}
GET  /api/market/regime
GET  /api/market/breadth
GET  /api/market/outlook
```

### News
```
GET  /api/news
GET  /api/news/{article_id}
GET  /api/news/sentiment
GET  /api/news/impact
```

### Analytics
```
GET  /api/portfolio
POST /api/portfolio/analyze
GET  /api/risk/assessment
POST /api/backtest
GET  /api/performance
```

## 6. Frontend Architecture

### Pages

```
/                          Dashboard (market overview, top opportunities)
/explore                   Instrument search and exploration
/forecast                  Forecast details and explanation
/portfolio                 Holdings, performance, analytics
/backtest                  Strategy testing and analysis
/news                      Financial news and sentiment
/models                    ML model performance tracking
/settings                  User preferences, configuration
/admin                     Administrative tools (admin only)
```

### Key Components

```
Dashboard
├── MarketTicker (live indices)
├── MarketOutlook (AI forecast)
├── OpportunitiesCard (top picks)
├── PortfolioSummary
├── PerformanceChart
└── NewsWidget

ForecastDetail
├── SignalBadge (bullish/bearish)
├── ProbabilityChart
├── PriceTargetZones
├── ExplanationPanel (SHAP, reasons)
├── Backtesting (historical performance)
└── RiskAssessment

InstrumentExplore
├── SearchBox
├── Chart (TradingView-style)
├── TechnicalIndicators
├── FundamentalMetrics
├── News (filtered)
├── Forecasts (multi-timeframe)
└── ComparisonTools

ModelPerformance
├── AccuracyChart
├── CalibrationPlot
├── DrawdownChart
├── ModelComparison
├── DriftIndicators
└── TrainingStatus
```

## 7. Data Model - Explanation

Every forecast includes a `Reasoning` object:

```python
Reasoning = {
  "summary": "Bullish momentum with strong technical setup",
  "supporting_factors": [
    {"factor": "RSI > 70", "strength": "moderate"},
    {"factor": "Above 20-day SMA", "strength": "strong"},
    {"factor": "Volume increase", "strength": "weak"},
  ],
  "opposing_factors": [
    {"factor": "Overbought", "strength": "moderate"},
  ],
  "uncertainties": ["Upcoming earnings", "Macro data tomorrow"],
  "invalidation_conditions": [
    "Close below 20-day SMA",
    "RSI drops below 50"
  ],
  "historical_similar": [
    {"date": "2024-01-15", "outcome": "correct", "return": 0.034}
  ],
  "model_agreement": {"bullish": "12/15", "bearish": "0/15", "neutral": "3/15"},
  "confidence": {"calibrated_probability": 0.68, "historical_accuracy": 0.62}
}
```

## 8. Feature Engineering

### Technical Features (40+)
- Price: Returns, momentum, volatility
- Trend: SMA, EMA, MACD, Supertrend
- Momentum: RSI, Stochastic, ROC
- Volume: OBV, VWAP, delivery %
- Support/Resistance: Pivots, Fibonacci
- Patterns: Candle patterns, breakouts

### Fundamental Features (20+)
- Valuation: P/E, P/B, PEG, EV/EBITDA
- Quality: ROE, ROCE, margins, FCF
- Growth: Revenue growth, EPS growth
- Payout: Dividend yield, buybacks
- Health: Debt ratio, interest coverage

### Macro Features (15+)
- Rates: RBI repo, reverse repo
- Inflation: CPI, wholesale prices
- Growth: GDP, industrial production
- Currency: USD/INR, capital flows
- Markets: VIX, global indices

### Derivatives (10+)
- Open interest, IV skew, Greeks
- Put/call ratio, max pain
- Futures basis, roll calendar

**All features are point-in-time-safe.** No future information leaks into training.

## 9. Backtesting Framework

### Walk-Forward Validation

```
Year 1-3: Train
Year 3-4: Validation
Year 4: Test (never touched during training)
         ↓
Year 2-4: Train
Year 4-5: Validation
Year 5: Test
         ↓
Year 3-5: Train
Year 5-6: Validation
Year 6: Test
```

### Cost Model

```
Transaction Cost = {
  "brokerage": 0.0003,           # 0.03%
  "stt": 0.001,                  # 0.1% (equity)
  "exchange_fee": 0.00001,       # 0.001%
  "stamp_duty": 0.00005,         # 0.005%
  "slippage": 0.0005,            # 0.05% (estimated)
  "market_impact": 0.0001,       # 0.01% (small orders)
}
```

### Performance Metrics

```
Accuracy:
  - Directional accuracy (% correct direction)
  - Balanced accuracy (macro-avg per class)
  - F1 score, precision, recall
  - ROC-AUC, PR-AUC
  - Brier score, log loss

Returns:
  - Gross return
  - Net return (after costs)
  - CAGR
  - Annualized Sharpe ratio
  - Sortino ratio (downside-only volatility)
  - Calmar ratio (return/max drawdown)
  - Maximum drawdown

Risk:
  - Volatility (annualized)
  - Value at Risk (VaR 95%)
  - Conditional VaR
  - Maximum loss
  - Recovery period

Trading:
  - Win rate
  - Average win / average loss
  - Profit factor
  - Expected value per trade
  - Number of signals
  - Trade frequency
```

## 10. ML Model Selection Strategy

### Phase 1: Baselines
- Mean return
- Buy & hold NIFTY
- Simple 20-day SMA crossover
- Logistic regression

### Phase 2: ML Ensemble
- XGBoost, LightGBM, CatBoost
- Random Forest, Extra Trees
- SVM classifier
- Ensemble voting (hard/soft)

### Phase 3: Deep Learning
- LSTM (univariate & multivariate)
- GRU
- Temporal Fusion Transformer
- N-BEATS

### Phase 4: Specialized
- Statistical (ARIMA, GARCH)
- Regime-switching (HMM)
- Bayesian (Gaussian Process)

### Selection Criteria
1. Must beat simple baseline on out-of-sample data
2. Must show consistent performance across regimes
3. Must not overfit (walk-forward validation)
4. Must have explainable features
5. Must have calibrated probabilities

## 11. Monitoring & Observability

### Metrics to Track

```
Forecast Metrics:
- Predictions generated/day
- Accuracy by timeframe
- Accuracy by instrument
- Accuracy by regime
- Probability calibration error

Model Metrics:
- Training time
- Inference latency
- Model size
- Feature importance drift
- Coefficient drift

System Metrics:
- API response times
- Database query times
- Cache hit rates
- Worker job duration
- Queue depth

Business Metrics:
- Simulated P&L
- Sharpe ratio
- Maximum drawdown
- Signal frequency
- Cost efficiency
```

### Alerts

```
- Model drift detected (accuracy drop >5%)
- Prediction accuracy <50%
- API latency >500ms
- Database connection failures
- Worker job failures
- Stale market data (>1 hour)
- Unusual volume in queue
```

## 12. Security & Data Integrity

### Authentication
- JWT access tokens (15 min TTL)
- Refresh tokens (14 day TTL)
- Rotating token family
- Argon2 password hashing

### Authorization
- Role-based access control (RBAC)
- Resource-level permissions
- Cross-tenant isolation
- Admin audit trail

### Data Protection
- Field-level encryption for sensitive data
- SSL/TLS in transit
- Backups encrypted
- PII handling per SEBI guidelines
- Data retention policies

### Audit Trail
- All mutations logged
- API calls tracked
- Database changes audited
- Failed predictions reviewed
- Model promotions approved

