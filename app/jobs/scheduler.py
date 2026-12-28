"""The timers that the Worker's crons ran: every 15 minutes, and every hour at :07 (Gmail documents). New: the CEO's message at 09:00 (app/ai/alerts.py)."""

import asyncio
import logging
from datetime import timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.clock import tz_offset
from app.core.env import Env

log = logging.getLogger("focacceria.jobs")


async def _run(env: Env, name: str, coro) -> None:
    """One job; a failure is written to the log, remembered for the morning message, and never stops the others."""
    try:
        await coro
    except Exception:  # noqa: BLE001
        log.exception("%s failed", name)
        try:
            from app.ai.alerts import job_failed

            await job_failed(env, name)
        except Exception:  # noqa: BLE001 — the database itself may be what failed
            log.warning("the failure of %s could not be written down", name)


async def every_15_minutes(env: Env) -> None:
    from app.services import bank, menu, stock, waybills

    jobs = []
    if env.settings.SYRVE_URL:
        jobs.append(_run(env, "stock check", stock.scheduled_stock_check(env)))
        jobs.append(_run(env, "menu costs", menu.scheduled_menu_costs(env)))
    jobs.append(_run(env, "bank sync", bank.scheduled_bank_sync(env)))
    jobs.append(_run(env, "waybills sync", waybills.scheduled_waybills(env)))
    jobs.append(_run(env, "clean-up of expired data", env.kv.delete_expired()))  # Cloudflare KV did this by itself
    await asyncio.gather(*jobs)


async def hourly(env: Env) -> None:
    from app.services import docs

    await _run(env, "docs sync", docs.scheduled_docs(env))


async def morning(env: Env) -> None:
    from app.ai import alerts

    await _run(env, "morning message", alerts.morning(env))


def start_scheduler(env: Env) -> AsyncIOScheduler:
    sched = AsyncIOScheduler(timezone="UTC")
    # max_instances=1: a run that is still busy is never started a second time at once
    sched.add_job(every_15_minutes, "cron", minute="*/15", args=[env], max_instances=1, coalesce=True, id="every15")
    sched.add_job(hourly, "cron", minute=7, args=[env], max_instances=1, coalesce=True, id="hourly")
    # late by up to an hour (the app was just starting) is still morning
    sched.add_job(morning, "cron", hour=9, minute=0, timezone=timezone(timedelta(hours=tz_offset(env))), args=[env], max_instances=1, coalesce=True, misfire_grace_time=3600, id="morning")
    sched.start()
    return sched
