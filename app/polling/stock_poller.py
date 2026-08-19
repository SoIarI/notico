"""stock.low / stock.out polling fallback (Section 3, 4, 8) — the only
events in the v1 catalog with no webhook equivalent. Everything else in
Notico is webhook-driven (Section 9.5).

Endpoint confirmed: GET /inventories/stocks/location/{id|all}?filter=lowStock
(https://ewity-api.readme.io/reference/listlocationstocks) — 'all' covers
every location accessible to the install, so no separate location-mapping
step is needed.

Run as a separate scheduled process (e.g. cron every N minutes calling
`poll_all_merchants` once), not inside the request/response path.
"""

import logging
from datetime import datetime, timedelta, timezone

import asyncpg
import httpx

from app.events import catalog
from app.ewity.client import store_headers
from app.queue.client import SendJob, push
from app.rules.engine import match_recipients

log = logging.getLogger("notico.poller")

RENOTIFY_COOLDOWN = timedelta(hours=24)


async def poll_all_merchants(pool: asyncpg.Pool, ewity_client: httpx.AsyncClient) -> None:
    async with pool.acquire() as conn:
        merchants = await conn.fetch(
            "select id, install_store_id from merchants where active = true and install_store_id is not null"
        )

    for merchant in merchants:
        try:
            await _poll_merchant(pool, ewity_client, merchant["id"], merchant["install_store_id"])
        except Exception:
            log.exception("stock poll failed for merchant=%s", merchant["id"])


async def _poll_merchant(pool: asyncpg.Pool, ewity_client: httpx.AsyncClient, merchant_id, install_store_id: str) -> None:
    resp = await ewity_client.get(
        "/inventories/stocks/location/all",
        params={"filter": "lowStock", "no_paginate": 1},
        headers=store_headers(install_store_id),
    )
    resp.raise_for_status()
    items = resp.json().get("data", [])

    async with pool.acquire() as conn:
        for item in items:
            variant = item["variant"]
            product_id = str(variant["product_id"])
            quantity = item["count"]
            event_type = catalog.STOCK_OUT if quantity == 0 else catalog.STOCK_LOW
            payload = {"product_id": product_id, "product_name": variant["product_name"], "quantity": quantity}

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
