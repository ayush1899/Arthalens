"""Celery task wrappers around the testable job functions."""

from __future__ import annotations

from tenacity import retry, stop_after_attempt, wait_exponential_jitter

from app.workers.celery_app import celery_app
from app.workers.jobs import (
    evaluate_alerts_job,
    ingest_news_job,
    refresh_provider_health_job,
)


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
