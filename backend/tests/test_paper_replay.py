from app.models.paper import PaperAccount
from app.providers.registry import get_registry
from sqlalchemy import select


def test_paper_replay(client, auth_headers, db, monkeypatch):
    headers = auth_headers()

    def trade(side, quantity):
        response = client.post(
            "/api/paper/orders",
            headers=headers,
            json={
                "side": side,
                "quantity": quantity,
                "symbol": "RELIANCE",
                "order_type": "market",
                "enforce_market_hours": False,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()

    def report():
        return client.get("/api/paper/report", headers=headers).json()

    assert trade("sell", 1)["status"] == "rejected"
    assert trade("buy", 1000000)["status"] == "rejected"
    buy = trade("buy", 110)
    assert buy["charges"]["total"] == buy["total_charges"]
    before = report()
    assert trade("sell", 111)["status"] == "rejected"
    trade("sell", 10)
    after = report()
    assert before["positions"][0]["avg_cost"] == after["positions"][0]["avg_cost"]
    assert after["positions"][0]["quantity"] == 100
    assert after["reconciliation"]["valid"]
    assert abs(after["equity"] - after["starting_cash"] - after["realized_pnl"] - after["unrealized_pnl"]) < 0.02
    market = get_registry().market
    quote = market.get_quote("RELIANCE")
    stale = quote.model_copy(update={"provenance": quote.provenance.model_copy(update={"is_stale": True})})
    monkeypatch.setattr(market, "get_quote", lambda *args: stale)
    assert report()["equity"] is None
    monkeypatch.setattr(market, "get_quote", lambda *args: None)
    assert report()["positions"][0]["market_value"] is None
    account = db.scalar(select(PaperAccount).where(PaperAccount.id == after["account_id"]))
    account.cash_balance += 1
    db.commit()
    assert "cash_mismatch" in client.get("/api/paper/reconciliation", headers=headers).json()["issues"]
