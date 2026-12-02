"""Options intraday scheduler.

When OPTIONS_SCHEDULER_ENABLED, cron jobs run in IST:
  * 08:45  Dhan login / token refresh (alerts on failure with a re-login button)
  * 09:17–15:30  per-interval tick evaluating running variants on the live bar
  * square-off time  flatten intraday positions + EOD summary

Off by default. Even when on, live orders still require the global live switch
and a per-variant live flag. On startup the runner reconciles OPEN positions so
a restart never loses track of a live position.
"""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from ..config import get_settings
from ..database import SessionLocal
from .calendar import IST
from . import runner

log = logging.getLogger("algodesk.options.scheduler")
_sched: BackgroundScheduler | None = None


def _with_session(fn):
    def wrapped():
        db = SessionLocal()
        try:
            fn(db)
        finally:
            db.close()
    return wrapped


def _tick(db):
    runner.scheduler_tick(db)


def _login(db):
    runner.daily_login(db)


def _square_off(db):
    from ..models import User
    for user in db.query(User).all():
        runner.square_off_user(db, user)


def startup_reconcile():
    """Restart safety — run once on app startup regardless of scheduler state."""
    db = SessionLocal()
    try:
        runner.reconcile_open_positions(db)
    finally:
        db.close()


def start():
    global _sched
    settings = get_settings()
    startup_reconcile()
    if not settings.options_scheduler_enabled:
        log.info("options scheduler disabled")
        return
    if _sched is not None:
        return
    _sched = BackgroundScheduler(daemon=True, timezone=IST)

    lh, lm = settings.dhan_login_time.split(":")
    _sched.add_job(_with_session(_login), CronTrigger(hour=int(lh), minute=int(lm)),
                   id="dhan_login", day_of_week="mon-fri")

    _sched.add_job(
        _with_session(_tick), "interval",
        seconds=max(settings.options_tick_seconds, 30),
        id="options_tick", max_instances=1, coalesce=True,
    )

    try:
        sh, sm = settings.options_square_off_time.split(":")
        _sched.add_job(_with_session(_square_off), CronTrigger(hour=int(sh), minute=int(sm)),
                       id="square_off", day_of_week="mon-fri")
    except ValueError:
        log.warning("invalid options_square_off_time")

    _sched.start()
    log.info("options scheduler started (login %s, tick %ss, square-off %s)",
             settings.dhan_login_time, settings.options_tick_seconds, settings.options_square_off_time)


def shutdown():
    global _sched
    if _sched is not None:
        _sched.shutdown(wait=False)
        _sched = None
