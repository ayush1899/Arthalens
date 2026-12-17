import uuid


def _email():
    return f"auth_{uuid.uuid4().hex[:10]}@example.com"


def test_register_and_login_flow(client):
    email = _email()
    r = client.post("/api/auth/register", json={"email": email, "password": "Passw0rd123"})
    assert r.status_code == 201
    assert r.json()["email"] == email
    assert "user" in r.json()["roles"]

    r = client.post("/api/auth/login", json={"email": email, "password": "Passw0rd123"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    assert token

    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == email


def test_weak_password_rejected(client):
    r = client.post("/api/auth/register", json={"email": _email(), "password": "short"})
    assert r.status_code == 422


def test_duplicate_registration_conflict(client):
    email = _email()
    client.post("/api/auth/register", json={"email": email, "password": "Passw0rd123"})
    r = client.post("/api/auth/register", json={"email": email, "password": "Passw0rd123"})
    assert r.status_code == 409


def test_wrong_password_rejected(client):
    email = _email()
    client.post("/api/auth/register", json={"email": email, "password": "Passw0rd123"})
    r = client.post("/api/auth/login", json={"email": email, "password": "WrongPass123"})
    assert r.status_code == 401


def test_unauthenticated_me_rejected(client):
    assert client.get("/api/auth/me").status_code == 401


def test_email_verification_with_demo_token(client):
    email = _email()
    r = client.post("/api/auth/register", json={"email": email, "password": "Passw0rd123"})
    token = r.headers.get("X-Demo-Verify-Token")
    assert token
    r = client.post("/api/auth/verify-email", json={"token": token})
    assert r.status_code == 200
    assert r.json()["is_email_verified"] is True


def test_refresh_rotation(client):
    email = _email()
    client.post("/api/auth/register", json={"email": email, "password": "Passw0rd123"})
    client.post("/api/auth/login", json={"email": email, "password": "Passw0rd123"})
    # cookie jar on the client carries the refresh token
    r = client.post("/api/auth/refresh")
    assert r.status_code == 200
    assert r.json()["access_token"]
