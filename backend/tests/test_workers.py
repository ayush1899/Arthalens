"""Worker job tests (run against the in-memory test DB via SessionLocal)."""

from app.workers.jobs import (
    evaluate_alerts_job,
    ingest_news_job,
    refresh_provider_health_job,
)


def test_ingest_news_job_idempotent():
    first = ingest_news_job()
    assert first["status"] == "success"
    # second run should write 0 (dedupe on source+url)
    second = ingest_news_job()
    assert second["status"] == "success"
    assert second["written"] == 0


def test_refresh_provider_health_job():
    result = refresh_provider_health_job()
    assert result["status"] == "ok"
    assert result["providers"] == 9


def test_evaluate_alerts_job_triggers(client, auth_headers):
    h = auth_headers()
    client.post(
        "/api/alerts",
        json={"alert_type": "price", "symbol": "RELIANCE", "condition": {"op": ">", "field": "last_price", "value": 1}},
        headers=h,
    )
    result = evaluate_alerts_job()
    assert result["status"] == "ok"
    assert result["triggered"] >= 1
