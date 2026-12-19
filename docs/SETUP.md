# Setup

## Prerequisites

- **Docker** + **Docker Compose** (recommended path), or
- **Python 3.12+** and **Node 20+** for local development.

## Environment

```bash
cp .env.example .env
```

Every setting is a `BMA_*` variable (plus `VITE_*` for the frontend build). Safe
demo defaults are provided; no real secrets are required to run in DEMO mode.
Key variables:

| Variable | Purpose | Default |
|----------|---------|---------|
| `BMA_PRODUCT_NAME` | Configurable product name | Bharat Market Advisor |
| `BMA_ENVIRONMENT` | development/test/staging/production | development |
| `BMA_DATA_MODE` | DEMO/DELAYED/LIVE | DELAYED |
| `BMA_DATABASE_URL` | SQLAlchemy URL | postgres in Docker, sqlite locally |
| `BMA_REDIS_URL` | Redis URL | redis://redis:6379/0 |
| `BMA_JWT_SECRET` | JWT signing secret | dev placeholder (change outside dev) |
| `BMA_FIELD_ENCRYPTION_KEY` | Fernet key for field encryption | derived from JWT secret in dev |

## Docker

```bash
docker compose up --build       # start everything
docker compose logs -f backend  # tail backend logs
docker compose exec backend alembic upgrade head   # manual migration (auto on start)
docker compose exec backend python -m app.seed.seed # manual seed
docker compose down             # stop
docker compose down -v          # stop + wipe volumes
```

Services: `postgres`, `redis`, `backend` (API, port 8000), `worker` (Celery),
`scheduler` (Celery beat), `frontend` (SPA), `proxy` (Nginx, port 8080).
Optional `--profile monitoring` adds `prometheus` (9090) and `grafana` (3000).

## Local (SQLite, no Docker)

```bash
cd backend
python -m venv .venv && . .venv/Scripts/activate   # or source .venv/bin/activate
pip install -r requirements.txt
export BMA_DATABASE_URL="sqlite:///./bma_dev.sqlite3"
alembic upgrade head
python -m app.seed.seed
uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm install
npm run dev     # http://localhost:5173
```

## Verifying the install

```bash
curl http://localhost:8000/api/health/ready
curl http://localhost:8000/api/meta        # shows data_mode=DEMO
```

DELAYED mode queries Yahoo Finance's chart endpoint for NSE/BSE quotes and
historical bars and Google News RSS for attributed headlines. These are free
personal-use/public feeds, not licensed exchange market-data APIs. Data from a
failed or unsupported feed falls back to visibly labelled DEMO data. The
`/api/meta` response, per-datum provenance and `X-Data-Mode` header show the
active mode.

## Troubleshooting

- **Scientific wheels fail to install locally on a very new Python** — use the
  Docker image (Python 3.12) or a 3.12 virtualenv. The core app and tests run
  without the scientific stack; only parts of the ML tooling use it.
- **Port already in use** — change the host port mappings in `docker-compose.yml`.
- **Fresh database** — `docker compose down -v` then `up` re-creates and re-seeds.
