"""stock.low / stock.out polling fallback (Section 3, 4, 8) — the only
events in the v1 catalog with no webhook equivalent. Everything else in
Notico is webhook-driven (Section 9.5).

Run as a separate scheduled process (e.g. cron every N minutes calling
`poll_all_merchants` once), not inside the request/response path.
"""

import logging
from datetime import datetime, timedelta, timezone

import asyncpg
import httpx

from app.events import catalog
from app.events.messages import render
from app.queue.client import SendJob, push
from app.rules.engine import match_recipients

log = logging.getLogger("notico.poller")

RENOTIFY_COOLDOWN = timedelta(hours=24)


async def poll_all_merchants(pool: asyncpg.Pool, ewity_client: httpx.AsyncClient) -> None:
    async with pool.acquire() as conn:
        merchants = await conn.fetch("select id, ewity_merchant_id from merchants where active = true")

    for merchant in merchants:
        try:
            await _poll_merchant(pool, ewity_client, merchant["id"], merchant["ewity_merchant_id"])
        except Exception:
            log.exception("stock poll failed for merchant=%s", merchant["id"])


async def _poll_merchant(pool: asyncpg.Pool, ewity_client: httpx.AsyncClient, merchant_id, ewity_merchant_id) -> None:
    # TODO: resolve the merchant's location id(s) — Notico only has
    # ewity_merchant_id today; confirm how locations map to that against
    # Ewity's API docs before wiring this up for real.
    resp = await ewity_client.get(
        "/stocks/location/{location_id}",  # placeholder path
        params={"filter": "lowStock"},
        headers={"X-Ewity-Merchant-Id": ewity_merchant_id},
    )
    resp.raise_for_status()
    items = resp.json().get("data", [])

    async with pool.acquire() as conn:
        for item in items:
            product_id = item["product_id"]
            quantity = item["quantity"]
            event_type = catalog.STOCK_OUT if quantity == 0 else catalog.STOCK_LOW
            payload = {"product_id": product_id, "product_name": item["product_name"], "quantity": quantity}

            if not await _should_notify(conn, merchant_id, product_id, event_type):
                continue

            matches = await match_recipients(conn, merchant_id, event_type, payload)
            for rule_id, recipient in matches:
                for channel in recipient.channels:
                    await push(
                        SendJob(
                            merchant_id=merchant_id,
                            rule_id=rule_id,
                            recipient_id=recipient.recipient_id,
                            channel=channel,
                            event_type=event_type,
                            payload=payload,
                        )
                    )

            if matches:
                await _mark_notified(conn, merchant_id, product_id, event_type)


async def _should_notify(conn: asyncpg.Connection, merchant_id, product_id: str, event_type: str) -> bool:
    row = await conn.fetchrow(
        "select last_notified_at from poll_alert_state where merchant_id = $1 and product_id = $2 and event_type = $3",
        merchant_id,
        product_id,
        event_type,
    )
    if row is None:
        return True
    return row["last_notified_at"] < (datetime.now(timezone.utc) - RENOTIFY_COOLDOWN)


async def _mark_notified(conn: asyncpg.Connection, merchant_id, product_id: str, event_type: str) -> None:
    await conn.execute(
        """
        insert into poll_alert_state (merchant_id, product_id, event_type, last_notified_at)
        values ($1, $2, $3, now())
        on conflict (merchant_id, product_id, event_type) do update set last_notified_at = now()
        """,
        merchant_id,
        product_id,
        event_type,
    )
