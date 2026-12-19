# Troubleshooting

## Backend import or cryptography error

Use Python 3.12 and reinstall the pinned dependencies in a clean virtual environment:

```powershell
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

## Database unavailable

```powershell
$env:BMA_DATABASE_URL="sqlite:///./bma_dev.sqlite3"
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
```

For Docker, verify PostgreSQL and Redis:

```bash
docker compose ps
docker compose logs postgres redis backend
```

## Frontend cannot reach backend

The Vite proxy targets `http://localhost:8000`. Ensure the backend is listening on
port 8000, then restart `npm run dev`.

## Playwright browser missing

```powers
cd frontend
npm exec playwright install chromium
npm run e2e
```

## Ports already in use

Stop the existing process or change the port passed to Vite/Uvicorn. For Docker,
change the host-side port mappings in `docker-compose.yml`.
