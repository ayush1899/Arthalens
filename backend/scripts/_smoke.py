"""Live smoke test against a running server (default http://127.0.0.1:8099)."""

import sys

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8099/api"
c = httpx.Client(base_url=BASE, timeout=20)
ok = 0
fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
        print(f"  PASS {name}")
    else:
        fail += 1
        print(f"  FAIL {name}")


# health + meta
check("health/live", c.get("/health/live").json()["status"] == "alive")
check("health/ready db ok", c.get("/health/ready").json()["checks"]["database"] == "ok")
meta = c.get("/meta").json()
check("meta data_mode DEMO", meta["data_mode"] == "DEMO")
check("meta personalized_advice off", meta["feature_flags"]["personalized_advice"] is False)

# auth: login as seeded admin
login = c.post("/auth/login", json={"email": "admin@example.com", "password": "Admin@12345"})
check("admin login", login.status_code == 200)
token = login.json().get("access_token")
h = {"Authorization": f"Bearer {token}"}

# market
idx = c.get("/market/indices").json()
check("indices >=5", len(idx) >= 5)
check("indices labelled DEMO", all(i["provenance"]["mode"] == "DEMO" for i in idx))
check("quote RELIANCE", c.get("/market/quote/RELIANCE").json()["symbol"] == "RELIANCE")
check("macro repo_rate", any(m["code"] == "repo_rate" for m in c.get("/market/macro").json()["indicators"]))

# stock detail with metric basis
sd = c.get("/stocks/RELIANCE").json()
check("stock fundamentals basis", all(
    m["basis"] in {"reported", "calculated", "estimated", "adjusted", "unavailable"}
    for m in sd["fundamentals"].values()
))

# news
news = c.get("/news").json()
check("news items present", news["count"] >= 1)

# gold + fd
check("gold benchmark kind", any(p["price_kind"] == "benchmark" for p in c.get("/gold/overview").json()["prices"]))
check("fd ranked", len(c.get("/fd/products").json()["items"]) >= 1)

# portfolio (per-user) create + analytics
pid = c.post("/portfolios", json={"name": "Smoke"}, headers=h).json()["id"]
c.post(f"/portfolios/{pid}/transactions",
       json={"symbol": "TCS", "txn_type": "buy", "quantity": 5, "price": 4000, "trade_date": "2024-01-01"},
       headers=h)
analytics = c.get(f"/portfolios/{pid}", headers=h).json()
check("portfolio analytics", analytics["summary"]["invested"] > 0)
check("VaR limitations present", "limitations" in analytics["risk"])

# paper trade
order = c.post("/paper/orders",
               json={"symbol": "RELIANCE", "side": "buy", "order_type": "market", "quantity": 5,
                     "enforce_market_hours": False},
               headers={**h, "Idempotency-Key": "smoke-1"})
check("paper order placed", order.status_code == 201 and order.json()["status"] in {"filled", "partial"})

# forecast + explanation
fc = c.get("/forecast/RELIANCE", params={"horizon": "1d"}, headers=h).json()
check("forecast has disclaimer", bool(fc.get("disclaimer")))
check("forecast has OOS evidence", "out_of_sample_performance" in fc)
check("forecast signal valid", fc["signal"] in {
    "bullish_research_signal", "bearish_research_signal", "neutral", "insufficient_confidence"})

# admin authorization
check("admin providers", c.get("/admin/providers", headers=h).status_code == 200)

print(f"\nSMOKE RESULT: {ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
