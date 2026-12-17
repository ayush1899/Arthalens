"""RBAC and authorization tests."""

import uuid

import app.core.database as database
from app.models.user import ROLE_ADMIN, Role, User
from sqlalchemy import select


def _email():
    return f"perm_{uuid.uuid4().hex[:10]}@example.com"


def _promote(email: str, role_name: str) -> None:
    with database.SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        role = db.scalar(select(Role).where(Role.name == role_name))
        user.roles.append(role)
        db.commit()


def _login(client, email, password="Passw0rd123"):
    client.post("/api/auth/register", json={"email": email, "password": password})
    token = client.post("/api/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_standard_user_cannot_access_admin(client):
    h = _login(client, _email())
    assert client.get("/api/admin/providers", headers=h).status_code == 403
    assert client.get("/api/admin/users", headers=h).status_code == 403


def test_admin_can_access_admin(client):
    email = _email()
    h = _login(client, email)
    _promote(email, ROLE_ADMIN)
    # re-login so the new role is in the token
    h = _login(client, email)
    r = client.get("/api/admin/providers", headers=h)
    assert r.status_code == 200
    assert "market" in r.json()


def test_admin_feature_flag_toggle_audited(client):
    email = _email()
    _login(client, email)
    _promote(email, ROLE_ADMIN)
    h = _login(client, email)
    r = client.put("/api/admin/feature-flags/personalized_advice", json={"enabled": True}, headers=h)
    assert r.status_code == 200
    logs = client.get("/api/admin/audit-logs", headers=h).json()
    assert any(entry["action"] == "admin.feature_flag" for entry in logs)


def test_backtest_requires_analyst_or_admin(client):
    h = _login(client, _email())
    # standard user cannot run backtests (analyst endpoint)
    assert client.post("/api/forecast/RELIANCE/backtest", headers=h).status_code == 403


def test_unauthenticated_cannot_create_portfolio(client):
    assert client.post("/api/portfolios", json={"name": "x"}).status_code == 401
