"""APScheduler ticks for periodic GTFS-RT polling and static refresh.

Only starts when ``RUN_SCHEDULER=true`` (see ``app/__init__.py``). The web
process should leave it false to avoid duplicate polls when running with
multiple gunicorn workers; deploy a single dedicated process for the scheduler
or run gunicorn with ``--workers 1``.
"""

from __future__ import annotations

import atexit
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from flask import Flask

from ..services.gtfs_rt import poll_once
from ..services.gtfs_static import load_static

logger = logging.getLogger(__name__)


def start_scheduler(app: Flask) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(daemon=True, timezone="UTC")

    rt_url = app.config["GTFS_RT_TRIP_UPDATES_URL"]
    rt_interval = app.config["RT_POLL_INTERVAL_SECONDS"]
    static_url = app.config["GTFS_STATIC_URL"]
    static_hours = app.config["STATIC_REFRESH_HOURS"]

    def _rt_tick():
        with app.app_context():
            try:
                poll_once(rt_url)
            except Exception:
                logger.exception("RT poll failed")

    def _static_tick():
        with app.app_context():
            try:
                load_static(static_url)
            except Exception:
                logger.exception("Static refresh failed")

    scheduler.add_job(_rt_tick, "interval", seconds=rt_interval, id="rt_poll")
    scheduler.add_job(_static_tick, "interval", hours=static_hours, id="static_refresh")
    scheduler.start()
    atexit.register(lambda: scheduler.shutdown(wait=False))
    logger.info(
        "Scheduler started: rt every %ds, static every %dh", rt_interval, static_hours
    )
    return scheduler
