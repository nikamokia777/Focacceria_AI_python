"""The timers that the Worker's crons ran: every 15 minutes, and every hour at :07 (Gmail documents)."""

import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.env import Env

log = logging.getLogger("focacceria.jobs")


async def _run(name: str, coro) -> None:
    """One job; a failure is written to the log and never stops the others (like ctx.waitUntil(...).catch(...))."""
    try:
        await coro
    except Exception:  # noqa: BLE001
        log.exception("%s failed", name)


async def every_15_minutes(env: Env) -> None:
    from app.services import bank, menu, stock, waybills

    jobs = []
    if env.settings.SYRVE_URL:
        jobs.append(_run("stock check", stock.scheduled_stock_check(env)))
        jobs.append(_run("menu costs", menu.scheduled_menu_costs(env)))
    jobs.append(_run("bank sync", bank.scheduled_bank_sync(env)))
    jobs.append(_run("waybills sync", waybills.scheduled_waybills(env)))
    jobs.append(_run("clean-up of expired data", env.kv.delete_expired()))  # Cloudflare KV did this by itself
    await asyncio.gather(*jobs)


async def hourly(env: Env) -> None:
    from app.services import docs

    await _run("docs sync", docs.scheduled_docs(env))


def start_scheduler(env: Env) -> AsyncIOScheduler:
    sched = AsyncIOScheduler(timezone="UTC")
    # max_instances=1: a run that is still busy is never started a second time at once
    sched.add_job(every_15_minutes, "cron", minute="*/15", args=[env], max_instances=1, coalesce=True, id="every15")
    sched.add_job(hourly, "cron", minute=7, args=[env], max_instances=1, coalesce=True, id="hourly")
    sched.start()
    return sched
