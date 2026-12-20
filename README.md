> December 2026 · [Application and model diagrams](docs/SYSTEM_GUIDE.md) · [Current results and restart checklist](docs/MONTH_END.md)

# ArthaLens

**Indian market intelligence. See the market clearly.**

Built by **Ayush Ranjan Srivastava** under **Jarvis Web Technologies**.

An educational Indian financial-market intelligence platform: NSE/BSE equities,
indices, gold, fixed deposits, RBI/macro indicators, verified news, portfolios,
watchlists, alerts, paper trading and **explainable, probabilistic** forecasting.

> **This is research and education software, not investment advice.** It never
> promises returns and never presents forecasts as certainties. The default local
> and Docker configuration uses **DELAYED** public market/news sources when they
> respond. Individual sources that are unavailable or unsupported fall back to
> clearly labelled **DEMO** fixtures; no data is represented as exchange-licensed
> real-time data.

The product name is configurable via `BMA_PRODUCT_NAME`.

---

## What's inside

- **Backend** — FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, Celery, PostgreSQL,
  Redis. A provider-abstraction layer wraps every datum in a provenance envelope
  (mode, source, timestamps, delay, licence, quality, staleness).
- **Frontend** — React + TypeScript + Vite + MUI + TanStack Query + Zustand +
  ECharts, with INR/lakh-crore formatting, IST, light/dark themes and a global
  data-mode badge.
- **Forecasting** — point-in-time-safe features, logistic baseline, walk-forward
  validation, calibration (Brier/log-loss/reliability), abstention, and a
  "Why am I seeing this?" explainability panel. Complex models are deployed only
  if they beat simple baselines out-of-sample.
- **Ops** — Docker Compose, Nginx reverse proxy, Prometheus/Grafana (optional),
  structured JSON logging, health/readiness/liveness endpoints, GitHub Actions CI.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full picture.

---

## Quick start (Docker — recommended)

Requires Docker + Docker Compose.

```bash
# 1. Configure environment (safe demo defaults; no real secrets needed)
cp .env.example .env

# 2. Start the full stack (frontend, API, Postgres, Redis, worker, scheduler, proxy)
docker compose up --build

# 3. Open the app
#    App (via reverse proxy):   http://localhost:8080
#    API docs (OpenAPI/Swagger): http://localhost:8080/api/docs
#    API direct:                 http://localhost:8000/api/docs
```

Migrations run automatically on backend start, and demo data is seeded when
`BMA_SEED_ON_START=true` (the default). To stop:

```bash
docker compose down            # stop
docker compose down -v         # stop and delete volumes (fresh DB next time)
```

Optional monitoring stack (Prometheus + Grafana):

```bash
docker compose --profile monitoring up --build
#    Prometheus: http://localhost:9090
#    Grafana:    http://localhost:3000  (anonymous viewer enabled)
```

### Demo logins (after seeding)

| Role    | Email                 | Password      |
|---------|-----------------------|---------------|
| User    | `user@example.com`    | `User@12345`  |
| Analyst | `analyst@example.com` | `Analyst@12345` |
| Admin   | `admin@example.com`   | `Admin@12345` |

---

## Local development (without Docker)

Python 3.12+ and Node 20+ required. The backend runs on SQLite locally with no
external services needed.

### Backend

```bash
cd backend
python -m venv .venv
# Windows:  .\.venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Use SQLite locally (no Postgres needed)
# Windows PowerShell:  $env:BMA_DATABASE_URL = "sqlite:///./bma_dev.sqlite3"
# bash:                export BMA_DATABASE_URL="sqlite:///./bma_dev.sqlite3"

alembic upgrade head          # apply migrations to an empty DB
python -m app.seed.seed       # seed demo data
uvicorn app.main:app --reload --port 8000
#    API docs: http://localhost:8000/api/docs
```

### Frontend

```bash
cd frontend
npm install
npm run dev
#    App: http://localhost:5173  (proxies /api to http://localhost:8000)
```

---

## Testing, linting, type checking

```bash
# Backend
cd backend
ruff check app alembic tests        # lint
ruff format --check app tests alembic  # format check
mypy app                            # type check
pytest                              # tests
pytest --cov=app --cov-report=term  # tests + coverage (target >=80%)

# Frontend
cd frontend
npm run typecheck
npm run test                        # Vitest unit/component tests
npm run build                       # production build
npm run e2e                         # Playwright E2E (needs the stack running; see below)
```

End-to-end tests run against a live stack:

```bash
docker compose up --build -d
cd frontend && E2E_BASE_URL=http://localhost:8080 npm run e2e
```

---

## Machine learning: train and backtest

```bash
cd backend
# Train + evaluate baseline direction models for a symbol (writes model cards)
python -m app.ml.train RELIANCE

# Run a reproducible walk-forward backtest (SYMBOL HORIZON SEED)
python -m app.ml.run_backtest RELIANCE 5d 42
```

Both compare the model against buy-and-hold, no-change, moving-average and
historical-frequency baselines and report out-of-sample calibration. A model is
deployable only if it beats every baseline on out-of-sample log loss.

---

## Secrets & configuration

All configuration is via `BMA_*` environment variables (see `.env.example`).
Never commit a real `.env`. For non-dev environments generate strong values:

```bash
# JWT secret
python -c "import secrets; print(secrets.token_hex(32))"
# Field-encryption key (Fernet)
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

See [docs/SECURITY.md](docs/SECURITY.md) and [docs/DATA_LICENSING.md](docs/DATA_LICENSING.md).

---

## Data modes — never confused

| Mode      | Meaning                                              | Badge            |
|-----------|------------------------------------------------------|------------------|
| `DEMO`    | Deterministic fixtures. Not real, not live.          | `DEMO DATA`      |
| `DELAYED` | Unofficial Yahoo Finance chart endpoint and attributed publisher RSS; exact exchange-feed rights and market-data delay are unverified. | `DELAYED DATA` |
| `LIVE`    | Licensed real-time feed (requires vendor credentials).| `LIVE DATA`     |

The mode is set by `BMA_DATA_MODE`. DELAYED mode uses public feeds; fallback data
is labelled DEMO in per-datum provenance. Yahoo's chart endpoint is unofficial
and its data licence is unknown; Google's RSS terms restrict use to personal,
non-commercial feed readers. LIVE still requires a licensed adapter (none ships),
otherwise the app stays in DEMO. See
[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

---

## Documentation

[Architecture](docs/ARCHITECTURE.md) ·
[Setup](docs/SETUP.md) ·
[Deployment](docs/DEPLOYMENT.md) ·
[API](docs/API.md) ·
[Data sources](docs/DATA_SOURCES.md) ·
[Data licensing](docs/DATA_LICENSING.md) ·
[Security](docs/SECURITY.md) ·
[Threat model](docs/THREAT_MODEL.md) ·
[Compliance](docs/COMPLIANCE_CHECKLIST.md) ·
[News verification](docs/NEWS_VERIFICATION.md) ·
[Model card](docs/MODEL_CARD.md) ·
[Backtesting](docs/BACKTESTING.md) ·
[Disaster recovery](docs/DISASTER_RECOVERY.md) ·
[Operations runbook](docs/OPERATIONS_RUNBOOK.md) ·
[Known limitations](docs/KNOWN_LIMITATIONS.md)

## Licence & disclaimer

Educational software. Not SEBI-registered investment advice. No guaranteed
returns. Verify all figures with official sources before any financial decision.
