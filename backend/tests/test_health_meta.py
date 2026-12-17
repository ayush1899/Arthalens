def test_liveness(client):
    r = client.get("/api/health/live")
    assert r.status_code == 200
    assert r.json()["status"] == "alive"


def test_readiness(client):
    r = client.get("/api/health/ready")
    assert r.status_code in (200, 503)
    assert r.json()["checks"]["database"] == "ok"


def test_meta_reports_demo_mode(client):
    r = client.get("/api/meta")
    assert r.status_code == 200
    body = r.json()
    assert body["data_mode"] == "DEMO"
    assert body["is_demo"] is True
    assert body["currency"] == "INR"
    assert body["timezone"] == "Asia/Kolkata"
    # personalized advice must be OFF by default
    assert body["feature_flags"]["personalized_advice"] is False
    assert body["feature_flags"]["real_broker_execution"] is False
    assert "DEMO" in body["disclaimers"]["mode"]


def test_response_carries_data_mode_header(client):
    r = client.get("/api/health")
    assert r.headers["X-Data-Mode"] == "DEMO"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
