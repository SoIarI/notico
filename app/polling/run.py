import asyncio
import logging

from app.db.client import get_pool
from app.ewity.client import make_client
from app.polling.stock_poller import poll_all_merchants

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("notico.poller.run")

POLL_INTERVAL_SECONDS = 5 * 60


async def run() -> None:
    pool = await get_pool()
    client = make_client()
    log.info("stock poller started, interval=%ss", POLL_INTERVAL_SECONDS)
    while True:
        await poll_all_merchants(pool, client)
        await asyncio.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    asyncio.run(run())
