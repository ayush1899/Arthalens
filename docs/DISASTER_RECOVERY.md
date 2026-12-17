# Disaster Recovery

## Objectives (suggested; set per environment)

- **RPO** (max data loss): ≤ 24h via daily backups (tighten with PITR/WAL).
- **RTO** (max downtime): ≤ 1h for a single-region restore.

## What to back up

- **PostgreSQL** — the system of record (users, portfolios, news, forecasts,
  audit logs, model registry).
- **Secrets** — `BMA_JWT_SECRET`, `BMA_FIELD_ENCRYPTION_KEY` and provider
  credentials (in your secrets manager, **not** in backups of the repo).
- **Object artifacts** — model cards under `backend/app/ml/artifacts/` if you
  persist trained models.

Redis is a cache/broker and is **not** a source of truth; it can be rebuilt.

## Backup (PostgreSQL)

```bash
# Logical backup (Docker)
docker compose exec -T postgres pg_dump -U bma -d bma --no-owner --format=custom > bma_$(date +%F).dump

# Encrypt at rest before storing off-site
gpg --symmetric --cipher-algo AES256 bma_$(date +%F).dump
```

Automate daily (cron / platform scheduler) and copy to off-site, versioned,
encrypted storage. On managed Postgres (e.g. Render), enable provider-managed
automated backups and point-in-time recovery.

## Restore

```bash
# 1. Start a clean database
docker compose up -d postgres

# 2. Restore the dump
docker compose exec -T postgres pg_restore -U bma -d bma --clean --if-exists < bma_YYYY-MM-DD.dump

# 3. Bring up the app (migrations are idempotent; they run on start)
docker compose up -d backend worker scheduler frontend proxy

# 4. Verify
curl -f http://localhost:8000/api/health/ready
```

Restore the field-encryption key **before** reading encrypted fields (e.g. MFA
secrets); a lost key makes those fields unrecoverable.

## Verification & drills

- After every restore run the smoke checks: auth login, `/api/meta` (confirms
  DEMO/DELAYED/LIVE), a market quote, a portfolio read.
- Run a restore drill at least quarterly and record RTO/RPO achieved.

## Failure playbooks

| Failure | Action |
|---------|--------|
| DB corruption/loss | Restore latest dump → run migrations → smoke test |
| Redis loss | Recreate; workers reconnect; re-run ingestion job if needed |
| Provider outage | App serves cached last-known values **with stale badges**; never silently as current |
| Bad deploy | Roll back image tag; migrations are additive — keep backward-compatible |
| Secret leak | Rotate `BMA_JWT_SECRET` (invalidates tokens), rotate provider keys, revoke sessions |
