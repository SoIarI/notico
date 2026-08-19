import asyncio
import logging
from datetime import datetime, timedelta, timezone

from app.config import settings
from app.db.client import get_pool
from app.ewity.client import make_client
from app.reporting.daily_summary import run_daily_summaries

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("notico.daily_summary.run")


def _seconds_until_next_run() -> float:
    now = datetime.now(timezone.utc)
    target = now.replace(hour=settings.daily_summary_hour_utc, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def run() -> None:
    pool = await get_pool()
    client = make_client()
    while True:
        delay = _seconds_until_next_run()
        log.info("next daily summary run in %.0fs", delay)
        await asyncio.sleep(delay)
        await run_daily_summaries(pool, client)


if __name__ == "__main__":
    asyncio.run(run())
