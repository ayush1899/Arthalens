@echo off
setlocal

cd /d "%~dp0"

echo ==================================================
echo ArthaLens - start local app
echo Frontend: http://127.0.0.1:5174
echo API:      http://127.0.0.1:8014
echo Ollama:   http://127.0.0.1:11434
echo ==================================================

where ollama >nul 2>nul
if errorlevel 1 (
  echo [INFO] Ollama was not found on PATH. Ollama-backed briefs will remain disabled.
) else (
  tasklist /FI "IMAGENAME eq ollama.exe" | findstr /I "ollama.exe" >nul
  if errorlevel 1 (
    start "Ollama" /min ollama serve
    timeout /t 3 /nobreak >nul
  )
  ollama list | findstr /I "qwen3:4b" >nul
  if errorlevel 1 (
    echo [INFO] Downloading the local Ollama model...
    ollama pull qwen3:4b
  )
  ollama list | findstr /I "arthalens-market" >nul
  if errorlevel 1 (
    echo [INFO] Creating the ArthaLens local market-brief model...
    ollama create arthalens-market -f "%~dp0backend\ollama\ArthaLensMarket.Modelfile"
  )
)

set BMA_DATA_MODE=DELAYED
set BMA_DATABASE_URL=sqlite:///./bma_dev.sqlite3
set BMA_CORS_ORIGINS=["http://127.0.0.1:5174"]
set BMA_OLLAMA_BASE_URL=http://127.0.0.1:11434
set BMA_OLLAMA_MODEL=arthalens-market

cd backend
if not exist ".venv\Scripts\python.exe" (
  echo [INFO] Creating the Python virtual environment...
  py -3.12 -m venv .venv
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if exist "data\models\flame2-hindi\model.safetensors" (
  ".venv\Scripts\python.exe" -m pip install -r requirements-hindi.txt
  if errorlevel 1 echo [WARNING] Hindi sentiment dependencies could not be installed.
)
".venv\Scripts\python.exe" -c "from app.models import Base; from app.core.database import engine; Base.metadata.create_all(engine); print('Database ready')"
".venv\Scripts\python.exe" -m app.seed.seed
if not exist "data\market_history.jsonl" (
  echo [INFO] Building the local historical market dataset...
  ".venv\Scripts\python.exe" -m scripts.collect_market_history
)
start "ArthaLens API" /D "%~dp0backend" "%~dp0backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8014
start "ArthaLens daily report scheduler" /D "%~dp0backend" "%~dp0backend\.venv\Scripts\python.exe" -m app.local_scheduler
cd ..\frontend
start "ArthaLens UI" /D "%~dp0frontend" npm.cmd run dev -- --host 127.0.0.1 --port 5174 --strictPort

timeout /t 8 /nobreak >nul
start "" "http://127.0.0.1:5174"

echo ArthaLens started. Keep both terminal windows open.
endlocal
