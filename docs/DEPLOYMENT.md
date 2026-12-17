# Deployment

Two paths: **local containers** (for evaluation) and **Render** (one practical
production target). A deployment is only "done" when the final checklist passes.

## Local full stack

```bash
cp .env.example .env
docker compose up --build
# App:      http://localhost:8080
# API docs: http://localhost:8080/api/docs
```

Migrations run on backend start; demo data seeds when `BMA_SEED_ON_START=true`.
Stop with `docker compose down` (add `-v` to wipe data).

## Production target: Render (blueprint)

`render.yaml` defines: managed PostgreSQL, Redis, the backend web service
(Docker), a Celery worker, a Celery beat scheduler, and the frontend static site.
Render provides HTTPS automatically.

### Steps

1. Push this repository to GitHub/GitLab.
2. In Render: **New → Blueprint**, select the repo. Render reads `render.yaml`.
3. Set the secrets Render marked `sync: false`:
   - `BMA_FIELD_ENCRYPTION_KEY` on `bma-backend`
     (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`).
   - `BMA_CORS_ORIGINS` on `bma-backend` = the frontend URL
     (e.g. `https://bma-frontend.onrender.com`).
   - `VITE_API_BASE_URL` on `bma-frontend` = `https://bma-backend.onrender.com/api`.
   - `BMA_JWT_SECRET` is auto-generated.
4. Apply. Render builds images, runs migrations (entrypoint) and seeds demo data.
5. Keep `BMA_DATA_MODE=DEMO` unless you have licensed credentials; set those per
   `docs/DATA_LICENSING.md` to switch to LIVE.

### Other targets

The same images run on AWS ECS/Fargate, GCP Cloud Run, Azure Container Apps or
Railway: provide managed Postgres + Redis, inject the same `BMA_*` env, run the
backend (role `api`), a worker and a beat scheduler, and serve the built
frontend behind HTTPS. Point Prometheus at the backend `/metrics` if desired.

## Production hardening (before real users)

- Set strong `BMA_JWT_SECRET` and `BMA_FIELD_ENCRYPTION_KEY` (never defaults).
- `BMA_ENVIRONMENT=production`, `BMA_COOKIE_SECURE=true`, strict `BMA_CORS_ORIGINS`.
- Terminate HTTPS at the platform/proxy; HSTS is sent in production.
- Managed Postgres with automated backups + PITR (see DISASTER_RECOVERY.md).
- Shared rate limiter + WAF/CDN in front of the API.
- Turn `BMA_SEED_ON_START=false` after first boot in long-lived environments.
- Configure `BMA_SENTRY_DSN` and OTLP endpoint for error/trace export.

## Definition of done (do NOT claim "live" until all pass)

- [ ] Service reachable over HTTPS.
- [ ] `alembic upgrade head` succeeded on the target DB.
- [ ] `/api/health/ready` returns 200 (DB ok).
- [ ] Secrets configured via the platform's secret store (not in the repo).
- [ ] Smoke tests pass (login, market quote, news, portfolio, forecast, admin).
- [ ] `/api/meta` shows the correct data mode and the UI badge matches.
- [ ] Provider/ingestion health visible in the admin console.

Until every box is checked, treat the deployment as **not live** and say so.
