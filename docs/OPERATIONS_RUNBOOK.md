# Operations Runbook

## Services

| Service | Role | Port | Health |
|---------|------|------|--------|
| proxy | Nginx reverse proxy | 8080 | `GET /` |
| frontend | SPA (static) | 80 (internal) | `GET /` |
| backend | FastAPI | 8000 | `/api/health/live`, `/api/health/ready` |
| worker | Celery worker | — | process up; `ingestion_runs` rows |
| scheduler | Celery beat | — | process up |
| postgres | database | 5432 | `pg_isready` |
| redis | cache/broker | 6379 | `redis-cli ping` |

## Health & readiness

- **Liveness:** `/api/health/live` — process is up.
- **Readiness:** `/api/health/ready` — checks DB (required) and Redis (degrades,
  not fails). Returns 503 if the DB is down.
- **Data mode:** `/api/meta` and the `X-Data-Mode` header on every response.

## Observability

- **Logs:** structured JSON to stdout (`BMA_LOG_JSON=true`), secret-redacted.
  `docker compose logs -f backend|worker|scheduler`.
- **Metrics:** Prometheus at `/metrics` (`bma_http_requests_total`,
  `bma_http_request_seconds`). Scrape config in `infra/prometheus/`.
- **Dashboards:** Grafana (`--profile monitoring`) auto-provisions a datasource
  and an overview dashboard.
- **Error tracking:** set `BMA_SENTRY_DSN` to enable Sentry.
- **Tracing:** OpenTelemetry-ready via `BMA_OTEL_EXPORTER_OTLP_ENDPOINT`.

## Scheduled jobs (Celery beat)

| Task | Schedule | Purpose |
|------|----------|---------|
| `ingest_news` | 15 min | Idempotent news ingest + verification |
| `refresh_provider_health` | 5 min | Update `provider_health` |
| `evaluate_alerts` | 1 min | Evaluate active price/volume alerts |

Trigger manually:

```bash
docker compose exec backend python -c "from app.workers.jobs import ingest_news_job; print(ingest_news_job())"
```

## Common tasks

```bash
# Apply migrations
docker compose exec backend alembic upgrade head
# Re-seed demo data
docker compose exec backend python -m app.seed.seed
# Create an admin (via DB) or promote through /api/admin/users/{id}/roles
# Tail logs
docker compose logs -f backend
```

## Reliability posture

- Provider calls: timeouts + retry with exponential backoff and jitter
  (`tenacity`); circuit-breaker state tracked in `provider_health`.
- Ingestion is idempotent (dedupe on natural keys), with run records and failure
  capture for dead-letter review in the admin console.
- Graceful degradation: cached last-known values are shown **with a visible
  stale badge** — never silently as current.

## Incident response

1. Check `/api/health/ready` and `docker compose ps`.
2. Check backend/worker logs and `provider_health` / `data_quality_events`.
3. For stale data: confirm the UI shows the stale badge; do not override.
4. For provider outage: app stays in DEMO/last-known with badges; no fake "live".
5. Escalate per on-call policy; record actions (audit log is append-only).

## Kill switch (real trading)

Real execution is off by default. If ever enabled, the `real_broker_execution`
feature flag (admin console) is the global kill switch — disabling it blocks all
live order placement immediately.
