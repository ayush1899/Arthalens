"""Pytest fixtures: deterministic, SQLite-backed, DEMO mode."""

from __future__ import annotations

import os
import uuid

import pytest

# Configure the environment BEFORE importing the app (settings read at import).
os.environ.setdefault("BMA_DATA_MODE", "DEMO")
os.environ.setdefault("BMA_ENVIRONMENT", "test")
os.environ.setdefault("BMA_JWT_SECRET", "test-secret-0123456789abcdef0123456789abcdef")
os.environ.setdefault("BMA_LOG_LEVEL", "CRITICAL")
os.environ["BMA_DATABASE_URL"] = "sqlite+pysqlite:///:memory:"

import app.core.database as database
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

# Rebind the engine to a shared in-memory SQLite usable across threads/connections.
_test_engine = create_engine(
    "sqlite+pysqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
    future=True,
)
database.engine = _test_engine
database.SessionLocal.configure(bind=_test_engine)

from app.api.deps import _reset_rate_limiter  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.services.auth_service import ensure_roles  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    Base.metadata.create_all(_test_engine)
    with database.SessionLocal() as db:
        ensure_roles(db)
        db.commit()
    yield
    Base.metadata.drop_all(_test_engine)


@pytest.fixture()
def db():
    session = database.SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client():
    _reset_rate_limiter()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def unique_email():
    return lambda: f"user_{uuid.uuid4().hex[:10]}@example.com"


def register_and_login(client: TestClient, email: str, password: str = "Passw0rd123") -> dict:
    """Return auth headers for a freshly registered + logged-in user."""
    client.post("/api/auth/register", json={"email": email, "password": password})
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def auth_headers(client):
    def _make(email: str | None = None, password: str = "Passw0rd123"):
        email = email or f"user_{uuid.uuid4().hex[:10]}@example.com"
        return register_and_login(client, email, password)

    return _make
