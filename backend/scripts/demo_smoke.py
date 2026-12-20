"""Serve a disposable loopback-only demo for local browser tests."""

import os
import secrets
import tempfile
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path


def run():
    import uvicorn
    from app.core.database import engine
    from app.main import app
    from app.models import Base
    from app.seed.seed import main as seed
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    Base.metadata.create_all(engine)
    with redirect_stdout(StringIO()):
        seed()

    app.mount("/assets", StaticFiles(directory=dist / "assets"))

    # Only the loopback test server serves the SPA through API middleware.
    # Match the frontend host for Emotion styles without changing API responses.
    @app.middleware("http")
    async def spa_styles(request, call_next):
        response = await call_next(request)
        if response.headers.get("content-type", "").startswith("text/html") and not request.url.path.startswith("/api"):
            policy = response.headers.get("Content-Security-Policy", "default-src 'self'")
            response.headers["Content-Security-Policy"] = policy + "; style-src 'self' 'unsafe-inline'"
        return response

    @app.get("/arthalens-logo.svg", include_in_schema=False)
    def logo():
        return FileResponse(dist / "arthalens-logo.svg")

    @app.get("/{route:path}", include_in_schema=False)
    def spa(route: str):
        return FileResponse(dist / "index.html")

    try:
        uvicorn.run(app, host="127.0.0.1", port=18743, access_log=False)
    finally:
        engine.dispose()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        os.environ.update(BMA_DATA_MODE="DEMO", BMA_ENVIRONMENT="test",
                          BMA_LOG_LEVEL="CRITICAL", BMA_JWT_SECRET=secrets.token_hex(32),
                          BMA_DATABASE_URL="sqlite+pysqlite:///" + Path(root, "demo.db").as_posix())
        from contextlib import chdir

        with chdir(root):
            run()
