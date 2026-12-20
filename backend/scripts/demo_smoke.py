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
