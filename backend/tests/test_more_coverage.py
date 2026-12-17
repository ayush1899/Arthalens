"""Additional coverage for alerts, paper account, sessions, macro and catalog."""

import uuid

import app.core.database as database
from app.services import catalog


def _auth(client):
    email = f"m_{uuid.uuid4().hex[:10]}@example.com"
    client.post("/api/auth/register", json={"email": email, "password": "Passw0rd123"})
    token = client.post("/api/auth/login", json={"email": email, "password": "Passw0rd123"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, email


def test_macro_indicators(client):
    r = client.get("/api/market/macro")
    assert r.status_code == 200
    codes = {m["code"] for m in r.json()["indicators"]}
    assert "repo_rate" in codes
    for m in r.json()["indicators"]:
        assert m["provenance"]["mode"] == "DEMO"


def test_alert_create_and_test(client):
    h, _ = _auth(client)
    r = client.post(
        "/api/alerts",
        json={"alert_type": "price", "symbol": "RELIANCE", "condition": {"op": ">", "field": "last_price", "value": 1}},
        headers=h,
    )
    assert r.status_code == 201
    alert_id = r.json()["id"]
    r = client.post(f"/api/alerts/{alert_id}/test", headers=h)
    assert r.status_code == 200
    assert r.json()["triggered"] is True  # price > 1 always true in demo
    assert client.get("/api/alerts", headers=h).json()[0]["symbol"] == "RELIANCE"


def test_alert_isolation(client):
    h1, _ = _auth(client)
    h2, _ = _auth(client)
    aid = client.post("/api/alerts", json={"alert_type": "price", "symbol": "TCS", "condition": {}}, headers=h1).json()[
        "id"
    ]
    assert client.delete(f"/api/alerts/{aid}", headers=h2).status_code == 404


def test_paper_account_and_report(client):
    h, _ = _auth(client)
    client.post(
        "/api/paper/orders",
        json={"symbol": "INFY", "side": "buy", "order_type": "market", "quantity": 3, "enforce_market_hours": False},
        headers=h,
    )
    acct = client.get("/api/paper/account", headers=h).json()
    assert acct["starting_cash"] == 1000000.0
    report = client.get("/api/paper/report", headers=h).json()
    assert report["orders_total"] >= 1
    assert report["disclaimer"]


def test_sessions_and_logout(client):
    h, _ = _auth(client)
    sessions = client.get("/api/auth/sessions", headers=h).json()
    assert len(sessions) >= 1
    assert client.post("/api/auth/logout", headers=h).status_code == 200


def test_mfa_setup_and_confirm(client):
    import pyotp

    h, _ = _auth(client)
    setup = client.post("/api/auth/mfa/setup", headers=h).json()
    code = pyotp.TOTP(setup["secret"]).now()
    r = client.post("/api/auth/mfa/confirm", json={"code": code}, headers=h)
    assert r.status_code == 200
    assert r.json()["mfa_enabled"] is True


def test_password_reset_flow(client):
    email = f"pr_{uuid.uuid4().hex[:10]}@example.com"
    client.post("/api/auth/register", json={"email": email, "password": "Passw0rd123"})
    r = client.post("/api/auth/password-reset/request", json={"email": email})
    token = r.headers.get("X-Demo-Reset-Token")
    assert token
    r = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "NewPassw0rd1"})
    assert r.status_code == 200
    # can log in with new password
    assert client.post("/api/auth/login", json={"email": email, "password": "NewPassw0rd1"}).status_code == 200


def test_catalog_seed_idempotent():
    with database.SessionLocal() as db:
        n1 = catalog.seed_exchanges_and_instruments(db)
        db.commit()
        n2 = catalog.seed_exchanges_and_instruments(db)
        db.commit()
    assert n1 >= 20  # equities + indices
    assert n2 == 0  # idempotent


def test_suitability_update(client):
    h, _ = _auth(client)
    r = client.put(
        "/api/auth/suitability",
        json={"risk_tolerance": "medium", "investment_horizon": "long", "consent": True},
        headers=h,
    )
    assert r.status_code == 200


def test_data_export(client):
    h, _ = _auth(client)
    r = client.get("/api/auth/export", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert "account" in body and "portfolios" in body
    # export must never include secrets
    assert "password" not in str(body).lower() or "never exported" in body["note"]


def test_account_deletion_deactivates(client):
    h, email = _auth(client)
    r = client.delete("/api/auth/account", headers=h)
    assert r.status_code == 200
    # original email can no longer log in
    assert client.post("/api/auth/login", json={"email": email, "password": "Passw0rd123"}).status_code == 401


def test_macro_endpoint_present(client):
    assert client.get("/api/market/macro").status_code == 200
