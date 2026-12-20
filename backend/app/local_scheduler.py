"""Dependency-light local daily scheduler for the one-click Windows launcher."""

from __future__ import annotations

import logging
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.core.database import SessionLocal
from app.services import ranking_ops
from app.services.daily_report_service import get_or_create_daily_report

log = logging.getLogger("arthalens.local-scheduler")


def run() -> None:
    zone = ZoneInfo(settings.report_timezone)
    log.info("local scheduler started timezone=%s report_time=22:00", settings.report_timezone)
    last_run: str | None = None
    monitored = None
    next_poll = 0.0
    while True:
        now = datetime.now(zone)
        day = now.date().isoformat()
        if now.hour == 22 and now.minute == 0 and last_run != day:
            try:
                with SessionLocal() as db:
                    report = get_or_create_daily_report(db, force=True)
                last_run = day
                log.info("next-session report generated for=%s assets=%s",
                         report.get("forecast_for"), report.get("coverage", {}).get("supported_assets"))
            except Exception:
                log.exception("scheduled report failed")
        if time.monotonic() >= next_poll:
            next_poll = time.monotonic() + 300
            try:
                ranking_ops.work()
                if (now.hour, now.minute) >= (18, 15) and monitored != day:
                    ranking_ops.scheduled()
                    monitored = day
            except Exception:
                log.exception("local ranking maintenance failed")
        time.sleep(max(5, 60 - datetime.now(zone).second))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
