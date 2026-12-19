# Database

The application uses SQLAlchemy 2 and Alembic. PostgreSQL 16 is the production/container
target. SQLite is supported for local development and tests.

## Schema management

```bash
cd backend
alembic upgrade head
```

Alembic migration: `backend/alembic/versions/3a54b851a17b_initial_schema.py`.

## Local SQLite

```powershell
$env:BMA_DATABASE_URL="sqlite:///./bma_dev.sqlite3"
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m app.seed.seed
```

SQLite foreign-key enforcement and timezone-safe UTC columns are enabled by the
application database configuration.

## PostgreSQL

`docker-compose.yml` creates `bma` database credentials for development. Production
must use managed PostgreSQL and secrets from a secret manager. The SQLAlchemy URL uses
the `postgresql+psycopg://` dialect and connection pooling.

## Backup

```bash
docker compose exec postgres pg_dump -U bma -d bma -Fc > bma-backup.dump
docker compose exec -T postgres pg_restore -U bma -d bma --clean --if-exists < bma-backup.dump
```

Test restores before relying on a backup. Do not commit database files or dumps.
