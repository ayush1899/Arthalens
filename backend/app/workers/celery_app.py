"""Celery application and beat schedule.

Start worker:    celery -A app.workers.celery_app.celery_app worker --loglevel=INFO
Start scheduler: celery -A app.workers.celery_app.celery_app beat --loglevel=INFO
"""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab
from zoneinfo import ZoneInfo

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
    timezone=ZoneInfo(settings.report_timezone),
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_retry_delay=5,
    task_time_limit=1800,
    task_soft_time_limit=1500,
    beat_schedule={
        "ranking-queue": {"task": "app.workers.tasks.ranking_queue", "schedule": 300.0},
        "ranking-monitor": {"task": "app.workers.tasks.ranking_monitor",
                            "schedule": crontab(hour=18, minute=15, day_of_week="1-5")},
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
        "generate-next-session-market-report": {
            "task": "app.workers.tasks.generate_next_day_report",
            "schedule": crontab(hour=22, minute=0),
        },
        "collect-market-history-eod": {
            "task": "app.workers.tasks.persist_market_snapshot",
            "schedule": crontab(hour=16, minute=15, day_of_week="1-5"),
        },
        "evaluate-expired-forecasts": {
            "task": "app.workers.tasks.evaluate_forecast_outcomes",
            "schedule": crontab(hour=16, minute=45),
        },
    },
)

# ensure tasks are registered
from app.workers import tasks  # noqa: E402,F401
