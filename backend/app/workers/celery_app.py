"""Celery application and beat schedule.

Start worker:    celery -A app.workers.celery_app.celery_app worker --loglevel=INFO
Start scheduler: celery -A app.workers.celery_app.celery_app beat --loglevel=INFO
"""

from __future__ import annotations

from celery import Celery

from app.core.config import settings
from app.core.logging import configure_logging

configure_logging()

celery_app = Celery(
    "bma",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_retry_delay=5,
    task_time_limit=120,
    beat_schedule={
        "ingest-news": {
            "task": "app.workers.tasks.ingest_news",
            "schedule": 900.0,  # every 15 minutes
        },
        "refresh-provider-health": {
            "task": "app.workers.tasks.refresh_provider_health",
            "schedule": 300.0,  # every 5 minutes
        },
        "evaluate-alerts": {
            "task": "app.workers.tasks.evaluate_alerts",
            "schedule": 60.0,  # every minute
        },
    },
)

# ensure tasks are registered
from app.workers import tasks  # noqa: E402,F401
