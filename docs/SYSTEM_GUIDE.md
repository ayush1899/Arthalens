# ArthaLens application and model guide

Start with the [month-end handoff](MONTH_END.md) for results and the next experiment.
The browser forecast, the ranking workflow and the private exchange experiments answer
different questions. A successful research run does not change a dashboard forecast.

## 1. Follow a request

~~~mermaid
flowchart LR
    A[React and Vite browser] --> B[FastAPI app.main]
    B --> C[Router and auth dependencies]
    C --> D[Market and stock services]
    C --> E[Forecast and rankings]
    C --> F[News and filing evidence]
    C --> G[Watchlists and paper portfolios]
    D --> H[Provider registry]
    E --> H
    E --> I[ML features and validation]
    G --> J[(Application database)]
    F --> J
    K[Scheduler or Celery] --> L[Maintenance and outcomes]
    L --> J
    L --> M[(Ranking job registry)]
~~~

Read [router registration](../backend/app/api/routers/__init__.py) for active route groups.
FastAPI mounts them under the configured API prefix. Use the running server's OpenAPI
schema for exact request bodies. Health and metadata help identify the active environment.
Auth protects user resources. Stocks and market pages supply context. Watchlists, alerts,
portfolio, fixed deposits and gold have separate services. Paper account records simulate
fills. The private experiments have no route to submit an order.

For a local demo see the [launcher instructions](../IMPLEMENTATION_STATUS.md#local-research-launcher).
The default temporary demo uses loopback port 18743. A demo proves the UI flow only.
Use [setup](SETUP.md), [API notes](API.md) and [operations](OPERATIONS_RUNBOOK.md)
for environment variables, endpoints and recovery. Never commit a token, .env or private model.

## 2. How a fact becomes usable

~~~mermaid
flowchart TD
    A[Read-only Upstox or licensed exchange reports] --> B[Resolve instrument and venue]
    B --> C[Stage bars and actions]
    C --> D{Calendar, OHLCV and source checks}
    D -->|Fail| E[Exclude and record reason]
    D -->|Pass| F[Reconcile and store history]
    F --> G[Point-in-time features]
    H[Filings and analyst previews] --> I[Check period, units and publication time]
    I --> G
    J[Flows, indices and macro releases] --> K[As-of snapshot]
    K --> G
    L[Fixture generator] --> M[Demo and tests only]
    N[Personal TejHQ cache] --> O[Offline audit only]
~~~

Use [Upstox setup](UPSTOX.md) for read-only access. Provider provenance travels with
the series. See [source constraints](DATA_LICENSING.md). Parquet exports support local
analytics with DuckDB. Application state uses the configured SQL database. Durable
ranking jobs have a separate local SQLite registry. A cache is not a database backup.

A quarter end says what was measured. A publication timestamp says when it became
knowable. In the private study the forecast must predate the release. A result becomes
eligible strictly after its availability date and expires after 100 calendar days in the
bank and sector matrices. A missing estimate has its own flag. The bank denominator is
net interest income. Other companies use sales. The normalized surprise divides actual
minus forecast by the larger of absolute forecast and 5% of the denominator. It is
clipped to ±1 and also entered with exponential decay over 30 days. Legacy filing features
have a separate 120-day window. Previous-session institutional flows expire after four
calendar days. Revised macro observations may still contain vintage bias.

The [intelligence service](../backend/app/services/intelligence.py) assembles dated
snapshots. Delivery, ownership and relative sector strength describe activity.
Option open interest measures outstanding contracts. Implied volatility is inferred
from option prices. Neither identifies the trader's intent. Check timestamp, expiry,
coverage and provenance before comparing snapshots.

## 3. What the forecast screen means

~~~mermaid
sequenceDiagram
    participant U as Browser
    participant S as Forecast service
    participant P as Historical provider
    participant M as Calibrated ensemble
    U->>S: Symbol and horizon
    S->>P: Request historical bars
    P-->>S: Values and provenance
    S->>S: Build features and matured labels
    S->>M: Walk forward over ordered folds
    M-->>S: Probabilities and validation metrics
    alt Eligible and within thresholds
        S-->>U: Direction, uncertainty and evidence
    else Missing evidence or failed gate
        S-->>U: Abstention and reasons
    end
~~~

[Forecast orchestration](../backend/app/services/forecast_service.py) uses returns,
momentum, RSI, price ranges, volume and volatility. The neutral bands for 1, 5 and 20
trading sessions are ±0.5%, ±1.5% and ±3%. For example, a 1% gain is up on the
one-session target but neutral on the five-session target. Opening gaps use separate labels.

[Ensemble code](../backend/app/ml/ensemble.py) fits boosted trees on chronological
samples. XGBoost learns corrections to earlier trees, LightGBM grows high-gain leaves
and CatBoost supplies another boosting model. Earlier validation Brier scores determine
inverse-error mixture weights when supported. A later window fits monotone isotonic
calibrators. Purging prevents overlapping label horizons crossing a split.
Lower Brier scores indicate smaller squared probability errors. Calibration error
compares predicted confidence with observed frequencies.

The close forecast checks confidence and out-of-sample accuracy against 85% and
up-class calibration error against 0.10. These are rejection criteria, not achieved
accuracy. Stale, demo, unverified, unusual or insufficient data, weak baseline performance
and missing calibration can also cause abstention. Read the reasons before the score.

## 4. Three paths through the models

~~~mermaid
flowchart LR
    A[Features through close t] --> B[Three-class forecast]
    A --> C[Cross-sectional XGBoost ranker]
    A --> D[Private frozen experiment]
    B --> E[Calibrated probabilities or abstention]
    C --> F[Relative order and rank correlation]
    D --> G[Logistic next-close probability]
    D --> H[Ridge relative return over 21 sessions]
    H --> I[Cost filter and portfolio weights]
    I --> J[Next open execution and cash replay]
    G --> K[Accuracy and Brier score]
~~~

The [ranker](../backend/app/ml/ranker.py) compares stocks on aligned sessions.
Ranking quality measures ordering. Profit also depends on entry, size, turnover and
costs. In the [private experiment](../backend/app/ml/sector_transfer.py), standardization
uses training moments and clips values to four standard deviations. Logistic regression
estimates the chance of a strictly higher next close. Ridge regression predicts the
stock's open-to-open return relative to the training basket after clipping extreme outcomes.
The last training label matures before the first evaluation decision.

Every 21 sessions the allocator centers scores, subtracts a round-trip cost hurdle,
compresses extremes with tanh and smooths the tilt with the previous tilt. The result
sums to one before the optional [cash rule](../backend/app/ml/exposure.py).
The cash rule caps the invested fraction at 20% divided by median annualized
20-session root-mean-square returns, up to 100%. It halves that fraction when
fewer than half the stocks have positive 63-session returns. Cash earns zero.
The simulator reconciles cash and units after fees, marks each open and sells at
the last open. Drawdown therefore excludes intraday extremes.

## 5. AI evidence and research tools

~~~mermaid
flowchart LR
    A[Permitted reports] --> B[Text extraction or OCR]
    B --> C[Passages with source and date]
    C --> D[BGE-M3 embeddings]
    D --> E[(Vector and text search)]
    F[User, symbol and as-of date] --> E
    E --> G[Retrieved passages]
    G --> H[Local Ollama evidence selection]
    H --> I[Check quotation against original]
    J[Headlines] --> K[Language and sentiment model]
    K --> L[Sentiment evidence]
~~~

[Document lookup](../backend/app/services/filing_evidence.py) scopes evidence to user,
symbol and time. BGE-M3 maps text to vectors. PostgreSQL with pgvector can search
similar passages alongside text matches. OCR can corrupt numbers. Compare pages
and dates with the source before using a figure. Ollama runs the configured local
language model. The recorded workstation used llama3.2:3b. Qwen3 8B requires a
separate suitable installation. FinBERT scores English financial tone subject to
licensing. FLAME2 Hindi handles Hindi financial headlines. Do not infer broad
Indic-language coverage or treat a sentiment label as a price prediction.

| Research component | Question answered and limitation |
|---|---|
| GRU and LSTM | Gated memory summarizes a rolling sequence. Evaluate chronologically against simpler classifiers. |
| Compact TFT | Attention and gating combine time steps. Inspect the horizon and input availability. |
| Chronos-2 | A pretrained forecaster produces future distributions from observed context. Keep its environment separate. |
| ARIMA and GARCH | Lag and innovation terms model serial dependence. Conditional variance models changing risk. |
| Filtered HMM | Updates latent regime probabilities using data to date. Future-smoothed states would leak information. |
| Isolation Forest | Short random partition paths flag unusual samples for investigation. |
| Quantiles and conformal intervals | Predict distribution bounds and use past residuals to adjust coverage. Recheck coverage after drift. |
| Dynamic ensembles | Reweight forecasts using matured past performance. Compare with a fixed blend. |
| Optuna and MLflow | Search training-fold settings and record experiment parameters, metrics and artifacts when enabled. |
| SHAP and drift diagnostics | Feature contributions explain model output. Distribution shifts prompt review. Neither establishes causation. |

These are separate workflows with optional dependencies. The month-end run used
logistic and ridge models only. See [temporal setup](TEMPORAL.md) and
[implementation evidence](../IMPLEMENTATION_STATUS.md#implementation-by-phase)
before assuming a model or monitoring integration is installed.

## 6. Review and recovery

~~~mermaid
flowchart TD
    A[Forecast and version] --> B[Wait for mature outcome]
    B --> C[Score error, calibration, drift and costs]
    C --> D[Train challenger on older data]
    D --> E[Independent validation and paper replay]
    E --> F{Review passed}
    F -->|No| G[Keep incumbent and record failure]
    F -->|Yes| H[Explicit promotion decision]
    H --> I[Monitor version and preserve rollback history]
    I --> B
~~~

Check scheduler ownership before replaying a job. Inspect job leases, source
timestamps and the model version before retrying. Preserve the previous model
and audit record. See [recovery](DISASTER_RECOVERY.md), [security](SECURITY.md)
and [private research](PRIVATE_RESEARCH.md). No private audit automatically
promotes a model or executes trades.
