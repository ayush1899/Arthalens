"""API integration tests across stocks, news, gold, FD, portfolio, watchlist, paper, forecast."""

import uuid


def _email():
    return f"d_{uuid.uuid4().hex[:10]}@example.com"


# ---------------- stocks ----------------
def test_stock_search_and_detail(client):
    r = client.get("/api/stocks/search", params={"q": "reli"})
    assert r.status_code == 200
    assert any(x["symbol"] == "RELIANCE" for x in r.json()["results"])

    r = client.get("/api/stocks/RELIANCE")
    body = r.json()
    assert body["symbol"] == "RELIANCE"
    # every fundamental metric declares its basis
    for metric in body["fundamentals"].values():
        assert metric["basis"] in {"reported", "calculated", "estimated", "adjusted", "unavailable"}
    assert body["provenance"]["mode"] == "DEMO"


def test_stock_history_and_filings(client):
    r = client.get("/api/stocks/RELIANCE/history")
    assert r.status_code == 200
    assert len(r.json()["bars"]) > 100
    r = client.get("/api/stocks/RELIANCE/filings")
    assert r.status_code == 200
    assert len(r.json()) >= 1


# ---------------- news ----------------
def test_news_feed_and_evidence(client):
    r = client.get("/api/news")
    body = r.json()
    assert body["count"] >= 1
    statuses = {a["verification_status"] for a in body["items"]}
    allowed = {
        "officially_confirmed",
        "corroborated",
        "single_source",
        "unverified",
        "disputed",
        "corrected",
        "retracted",
    }
    assert statuses.issubset(allowed)
    first = body["items"][0]
    r2 = client.get(f"/api/news/{first['id']}")
    assert r2.status_code == 200
    assert "evidence" in r2.json()


def test_news_tier_filter(client):
    r = client.get("/api/news", params={"tier": 1})
    for item in r.json()["items"]:
        assert item["publisher_tier"] == 1


# ---------------- gold & FD ----------------
def test_gold_distinguishes_price_kinds(client):
    r = client.get("/api/gold/overview")
    body = r.json()
    kinds = {p["price_kind"] for p in body["prices"]}
    assert "benchmark" in kinds
    assert "benchmark" in body["price_kinds_explained"]
    assert body["prices"][0]["provenance"]["mode"] == "DEMO"


def test_fd_products_ranked_with_assumptions(client):
    r = client.get("/api/fd/products", params={"amount": 100000})
    body = r.json()
    assert body["count"] >= 1
    assert "ranking_note" in body["assumptions"]
    # ranked descending by score
    scores = [row["ranking"]["score"] for row in body["items"]]
    assert scores == sorted(scores, reverse=True)


def test_fd_calculator_endpoint(client):
    r = client.post(
        "/api/fd/calculate",
        json={"principal": 100000, "annual_rate_pct": 7.0, "tenure_days": 365},
    )
    body = r.json()
    assert abs(body["maturity_amount"] - 107185.90) < 1.0


# ---------------- portfolio + cross-user isolation ----------------
def test_portfolio_lifecycle_and_analytics(client, auth_headers):
    h = auth_headers()
    r = client.post("/api/portfolios", json={"name": "Core", "benchmark": "NIFTY50"}, headers=h)
    pid = r.json()["id"]
    client.post(
        f"/api/portfolios/{pid}/transactions",
        json={"symbol": "RELIANCE", "txn_type": "buy", "quantity": 10, "price": 1200, "trade_date": "2024-01-01"},
        headers=h,
    )
    r = client.get(f"/api/portfolios/{pid}", headers=h)
    body = r.json()
    assert body["summary"]["invested"] > 0
    assert len(body["holdings"]) == 1
    assert "limitations" in body["risk"]  # VaR limitations stated


def test_users_cannot_access_each_others_portfolios(client, auth_headers):
    h1 = auth_headers()
    h2 = auth_headers()
    pid = client.post("/api/portfolios", json={"name": "Private"}, headers=h1).json()["id"]
    # user 2 must not see or fetch user 1's portfolio
    assert client.get(f"/api/portfolios/{pid}", headers=h2).status_code == 404
    assert all(p["id"] != pid for p in client.get("/api/portfolios", headers=h2).json())
    assert client.delete(f"/api/portfolios/{pid}", headers=h2).status_code == 404


def test_csv_import(client, auth_headers):
    h = auth_headers()
    pid = client.post("/api/portfolios", json={"name": "Imp"}, headers=h).json()["id"]
    csv_data = "symbol,txn_type,quantity,price,trade_date\nTCS,buy,5,4000,2024-02-01\n"
    r = client.post(
        f"/api/portfolios/{pid}/import",
        files={"file": ("p.csv", csv_data, "text/csv")},
        headers=h,
    )
    assert r.json()["imported"] == 1


# ---------------- watchlist ----------------
def test_watchlist_flow(client, auth_headers):
    h = auth_headers()
    wid = client.post("/api/watchlists", json={"name": "Faves"}, headers=h).json()["id"]
    client.post(f"/api/watchlists/{wid}/items", json={"symbol": "INFY"}, headers=h)
    body = client.get(f"/api/watchlists/{wid}", headers=h).json()
    assert body["items"][0]["symbol"] == "INFY"
    assert body["items"][0]["quote"]["provenance"]["mode"] == "DEMO"


# ---------------- paper trading ----------------
def test_paper_order_and_idempotency(client, auth_headers):
    h = auth_headers()
    order = {
        "symbol": "RELIANCE",
        "side": "buy",
        "order_type": "market",
        "quantity": 5,
        "enforce_market_hours": False,
    }
    r = client.post("/api/paper/orders", json=order, headers={**h, "Idempotency-Key": "k-123"})
    assert r.status_code == 201
    assert r.json()["status"] in {"filled", "partial"}
    # same idempotency key -> conflict (no duplicate order)
    r2 = client.post("/api/paper/orders", json=order, headers={**h, "Idempotency-Key": "k-123"})
    assert r2.status_code == 409


def test_paper_preview_charges(client, auth_headers):
    h = auth_headers()
    r = client.post("/api/paper/preview", json={"side": "buy", "quantity": 10, "price": 100}, headers=h)
    assert r.json()["charges"]["stt"] == 1.0


# ---------------- forecast ----------------
def test_forecast_endpoint_requires_auth(client):
    assert client.get("/api/forecast/RELIANCE").status_code == 401


def test_forecast_endpoint(client, auth_headers):
    h = auth_headers()
    r = client.get("/api/forecast/RELIANCE", params={"horizon": "1d"}, headers=h)
    body = r.json()
    assert body["disclaimer"]
    assert body["signal"] in {
        "bullish_research_signal",
        "bearish_research_signal",
        "neutral",
        "insufficient_confidence",
    }
    assert "out_of_sample_performance" in body


def test_local_ollama_status_endpoint(client, auth_headers):
    r = client.get("/api/forecast/ai-status", headers=auth_headers())
    assert r.status_code == 200
    body = r.json()
    assert body["provider"] == "local-ollama"
    assert body["model"]


def test_daily_forecast_report_requires_auth_and_returns_snapshot(client, auth_headers, monkeypatch):
    from app.services import daily_report_service

    snapshot = {"report_date": "2025-01-02", "items": [], "coverage": {"supported_assets": 0}}
    monkeypatch.setattr(daily_report_service, "get_or_create_daily_report", lambda db: snapshot)
    assert client.get("/api/forecast/daily-report").status_code == 401
    response = client.get("/api/forecast/daily-report", headers=auth_headers())
    assert response.status_code == 200
    assert response.json() == snapshot
