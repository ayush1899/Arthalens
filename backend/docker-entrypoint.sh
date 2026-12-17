#!/usr/bin/env bash
set -euo pipefail

# Wait for the database to accept connections before migrating.
python - <<'PY'
import os, time, sys
import sqlalchemy as sa

url = os.environ.get("BMA_DATABASE_URL", "")
if url.startswith("sqlite"):
    sys.exit(0)

engine = sa.create_engine(url, pool_pre_ping=True)
for attempt in range(60):
    try:
        with engine.connect() as c:
            c.execute(sa.text("SELECT 1"))
        print("database is ready")
        break
    except Exception as exc:  # noqa: BLE001
        print(f"waiting for database ({attempt+1}/60): {exc}")
        time.sleep(2)
else:
    print("database not reachable, exiting")
    sys.exit(1)
PY

ROLE="${BMA_ROLE:-api}"

if [ "$ROLE" = "api" ]; then
  echo "Running database migrations..."
  alembic upgrade head

  if [ "${BMA_SEED_ON_START:-false}" = "true" ]; then
    echo "Seeding demo data..."
    python -m app.seed.seed || echo "seed step reported a non-zero status (continuing)"
  fi
fi

echo "Starting process (role=$ROLE): $*"
exec "$@"
