import asyncio
import logging

import httpx

from app.billing.stub import StubBillingProvider
from app.channels.base import NotificationAdapter, NotificationResult
from app.channels.telegram import TelegramAdapter
from app.channels.viber import ViberAdapter
from app.channels.whatsapp import WhatsAppAdapter
from app.config import settings
from app.db.client import get_pool
from app.events.messages import render
from app.queue.client import pop_blocking

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("notico.dispatcher")

_shutdown = asyncio.Event()


async def _log_delivery(pool, job, result) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            insert into notification_log
                (merchant_id, rule_id, recipient_id, channel, status, provider_message_id, cost_cents, error)
            values ($1, $2, $3, $4, $5, $6, $7, $8)
            """,
            job.merchant_id,
            job.rule_id,
            job.recipient_id,
            job.channel,
            "sent" if result.success else "failed",
            result.provider_message_id,
            result.cost_cents,
            result.error,
        )


async def run() -> None:
    pool = await get_pool()
    http_client = httpx.AsyncClient(timeout=10.0)
    billing = StubBillingProvider()

    adapters: dict[str, NotificationAdapter] = {
        "telegram": TelegramAdapter(settings.telegram_bot_token, pool, http_client),
        # whatsapp/viber are registered but not functional yet — both
        # report a clear "not configured" NotificationResult so a job for
        # either channel still gets a notification_log row instead of
        # vanishing silently. See app/channels/whatsapp.py, viber.py.
        "whatsapp": WhatsAppAdapter(http_client),
        "viber": ViberAdapter(http_client),
    }

    log.info("dispatcher started, watching queue=%s", settings.send_queue_key)

    while not _shutdown.is_set():
        job = await pop_blocking(timeout_seconds=5)
        if job is None:
            continue

        adapter = adapters.get(job.channel)
        if adapter is None:
            log.warning("no adapter registered for channel=%s, dropping job", job.channel)
            continue

        message = render(job.event_type, job.payload)

        try:
            result = await adapter.send(job.merchant_id, job.recipient_id, message)
        except Exception as e:  # adapter network/API failure — log, don't crash the loop
            log.exception("send failed for merchant=%s recipient=%s", job.merchant_id, job.recipient_id)
            result = NotificationResult(success=False, error=str(e))

        await _log_delivery(pool, job, result)
        if result.success and result.cost_cents:
            await billing.record_usage(job.merchant_id, job.channel, result.cost_cents)


if __name__ == "__main__":
    asyncio.run(run())
