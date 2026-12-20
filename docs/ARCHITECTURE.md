> December 2026 · [Application and model diagrams](SYSTEM_GUIDE.md) · [Current results and restart checklist](MONTH_END.md)

# Architecture

ArthaLens is a **modular monolith**: one deployable backend with
clearly separated domains that could later be split into services.

## High-level

```
                         ┌─────────────────────────┐
  Browser  ──HTTPS──▶    │  Nginx reverse proxy     │
                         │  / → frontend  /api → API │
                         └───────────┬──────────────┘
                     ┌───────────────┴───────────────┐
                     ▼                                ▼
        ┌────────────────────┐            ┌────────────────────┐
        │ Frontend (SPA)     │            │ FastAPI backend    │
        │ React/TS/MUI/ECharts│           │ (uvicorn)          │
        └────────────────────┘            └─────────┬──────────┘
                                                     │
                 ┌───────────────────────────────────┼───────────────────────┐
                 ▼                                     ▼                       ▼
        ┌──────────────┐                      ┌──────────────┐        ┌──────────────┐
        │ PostgreSQL   │                      │ Redis        │        │ Providers    │
        │ (SQLAlchemy) │                      │ cache/broker │        │ (fixtures or │
        └──────────────┘                      └──────┬───────┘        │  licensed)   │
                                                     │                └──────────────┘
                                   ┌─────────────────┴─────────────────┐
                                   ▼                                   ▼
                          ┌──────────────┐                    ┌──────────────┐
                          │ Celery worker│                    │ Celery beat  │
                          │ (ingest/eval)│                    │ (scheduler)  │
                          └──────────────┘                    └──────────────┘
```

## Backend layout (`backend/app`)

| Package        | Responsibility |
|----------------|----------------|
| `core/`        | config, structured logging, DB engine, security (Argon2/JWT/Fernet), provenance envelope, Indian formatting, errors, disclaimers |
| `models/`      | SQLAlchemy 2 ORM for all domains (users, market, company, news, gold, fd, portfolio, paper, forecast, ops) |
| `schemas/`     | Pydantic request/response models |
| `providers/`   | Abstract interfaces + normalized DTOs + a fixture (DEMO) implementation + registry |
| `services/`    | Business logic (auth, news verification, FD maths, portfolio analytics, paper engine, forecasts) |
| `ml/`          | Point-in-time features, logistic model, baselines, calibration, walk-forward backtester, train/backtest CLIs |
| `api/routers/` | HTTP endpoints grouped by domain |
| `workers/`     | Celery app, scheduled jobs, task wrappers |
| `seed/`        | Deterministic demo seed |

## Data-provider abstraction

Every provider implements one of nine interfaces (`MarketDataProvider`,
`HistoricalDataProvider`, `CorporateFilingsProvider`, `NewsProvider`,
`GoldPriceProvider`, `FixedDepositProvider`, `MacroEconomicDataProvider`,
`BrokerProvider`, `NotificationProvider`) and returns normalized DTOs, each
carrying a `Provenance` envelope:

```
provider_name, mode (DEMO/DELAYED/LIVE), source_url, exchange_or_institution,
retrieved_at, market_timestamp, data_class (real_time/delayed/end_of_day),
delay_seconds, licence, quality, validation, last_successful_update,
is_stale, staleness_reason, raw_record_id
```

The `ProviderRegistry` selects implementations by `BMA_DATA_MODE` and credential
availability. With no licensed credentials it returns fixture providers and logs
that choice — business logic is identical regardless of vendor.

## Request lifecycle

1. Nginx routes `/api/*` to FastAPI, everything else to the SPA.
2. Middleware attaches a request id, records Prometheus metrics, and sets
   security headers + `X-Data-Mode`.
3. Dependencies resolve the DB session, authenticated user (JWT) and RBAC.
4. Routers call services; services call the provider registry and persist via
   SQLAlchemy.
5. Errors become a consistent JSON envelope (`{"error": {code, message}}`).

## Why a modular monolith

Lower operational overhead for a single team, transactional consistency across
domains, and clean seams (providers, services) so a domain (e.g. news ingestion
or forecasting) can later move to its own service without rewriting callers.
