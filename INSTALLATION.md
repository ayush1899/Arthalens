# Installation

## Prerequisites

- Windows 10/11, macOS, or Linux
- Python 3.12 (required by the project)
- Node.js 20+ and npm
- Docker Desktop with Compose is recommended for PostgreSQL/Redis deployment

## Local development (SQLite)

```powershell
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

Copy-Item .env.example .env
cd backend
$env:BMA_DATABASE_URL="sqlite:///./bma_dev.sqlite3"
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m app.seed.seed
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Docker

```bash
cp .env.example .env
docker compose up --build
```

Open `http://localhost:8080`. Docker PostgreSQL and Redis data is stored in named volumes.
