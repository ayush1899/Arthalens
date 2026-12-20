"""Celery task wrappers around the testable job functions."""

from __future__ import annotations

from tenacity import retry, stop_after_attempt, wait_exponential_jitter

from app.workers.celery_app import celery_app
from app.workers.jobs import (
    evaluate_alerts_job,
    ingest_news_job,
    refresh_provider_health_job,
)


@celery_app.task(name="app.workers.tasks.persist_market_snapshot")
def persist_market_snapshot():
    from app.core.database import SessionLocal
    from app.services.market_data_pipeline import persist_snapshot

    with SessionLocal() as db:
        return persist_snapshot(db)


@celery_app.task(name="app.workers.tasks.evaluate_forecast_outcomes")
def evaluate_forecast_outcomes():
    from app.core.database import SessionLocal
    from app.services.learning_service import evaluate_expired_forecasts

    with SessionLocal() as db:
        return evaluate_expired_forecasts(db)


@celery_app.task(name="app.workers.tasks.generate_next_day_report", bind=True, max_retries=2)
def generate_next_day_report(self):
    """Persist the next-session outlook every evening in Asia/Kolkata."""
    from app.core.database import SessionLocal
    from app.services.daily_report_service import get_or_create_daily_report

    try:
        with SessionLocal() as db:
            report = get_or_create_daily_report(db, force=True)
        return {"status": "success", "report_date": report.get("report_date"),
                "assets": report.get("coverage", {}).get("supported_assets", 0)}
    except Exception as exc:
        raise self.retry(exc=exc, countdown=60)


@celery_app.task(name="app.workers.tasks.ingest_news", bind=True, max_retries=3)
def ingest_news(self):
    @retry(stop=stop_after_attempt(3), wait=wait_exponential_jitter(initial=1, max=20))
    def _run():
        return ingest_news_job()

    return _run()


@celery_app.task(name="app.workers.tasks.refresh_provider_health")
def refresh_provider_health():
    return refresh_provider_health_job()


@celery_app.task(name="app.workers.tasks.evaluate_alerts")
def evaluate_alerts():
    return evaluate_alerts_job()


@celery_app.task(name="app.workers.tasks.ranking_queue")
def ranking_queue():
    from app.services.ranking_ops import work

    return work()


@celery_app.task(name="app.workers.tasks.ranking_monitor")
def ranking_monitor():
    from app.services.ranking_ops import scheduled

    return scheduled()
