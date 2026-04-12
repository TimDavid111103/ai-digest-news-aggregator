"""
Scheduler entry point — runs the digest pipeline on the cron schedule
defined in config/preferences.yaml (digest.schedule_cron).

This file is the process entry point for the Render background worker:
    uv run python app/scheduler/jobs.py
"""
from __future__ import annotations

import asyncio
import logging

from dotenv import load_dotenv

load_dotenv()

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import load_config
from app.agents.orchestrator import run_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


async def _run_pipeline_safe() -> None:
    """Wrapper so a pipeline failure logs the error but doesn't kill the scheduler."""
    try:
        await run_pipeline()
    except Exception:
        logger.exception("Pipeline run failed")


async def main() -> None:
    config = load_config()
    cron = config.digest.schedule_cron

    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        _run_pipeline_safe,
        CronTrigger.from_crontab(cron),
        id="digest",
        name="Daily digest pipeline",
        max_instances=1,
    )
    scheduler.start()
    logger.info("Scheduler started — cron: %s", cron)

    try:
        await asyncio.Event().wait()  # run forever
    except (KeyboardInterrupt, SystemExit):
        logger.info("Shutting down scheduler")
        scheduler.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
