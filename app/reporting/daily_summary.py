"""sale.daily_summary (Section 4, 10) — no source webhook, built as a
scheduled query against the bills API rather than accumulated from
bill.created events (per decision: more accurate, worth the scheduler).

Endpoint confirmed: GET /sales/bills/location/{id|all}?q_type=sale&q_created_at=<date>,<date>
(https://ewity-api.readme.io/reference/listbillsforlocation)
"""

import logging
from datetime import datetime, timedelta, timezone

import asyncpg
import httpx

from app.events import catalog
from app.ewity.client import store_headers
from app.queue.client import SendJob, push
from app.rules.engine import match_recipients

log = logging.getLogger("notico.daily_summary")

# Notico is Maldives-only for now (Section 2.1) — q_created_at is filtered
# "in the company timezone" server-side by Ewity, so the date string we
# send just needs to match the merchant's local calendar day. A fixed
# UTC+5 offset stands in for that until a per-merchant timezone field
# exists (there isn't one yet — see config.py's daily_summary_hour_utc).
COMPANY_UTC_OFFSET = timedelta(hours=5)


async def run_daily_summaries(pool: asyncpg.Pool, ewity_client: httpx.AsyncClient) -> None:
    async with pool.acquire() as conn:
        merchants = await conn.fetch(
            "select id, install_store_id from merchants where active = true and install_store_id is not null"
        )

    local_date = (datetime.now(timezone.utc) + COMPANY_UTC_OFFSET).date().isoformat()

    for merchant in merchants:
        try:
            await _summarize_merchant(pool, ewity_client, merchant["id"], merchant["install_store_id"], local_date)
        except Exception:
            log.exception("daily summary failed for merchant=%s", merchant["id"])


async def _summarize_merchant(pool: asyncpg.Pool, ewity_client: httpx.AsyncClient, merchant_id, install_store_id: str, local_date: str) -> None:
    resp = await ewity_client.get(
        "/sales/bills/location/all",
        params={"q_type": "sale", "q_created_at": f"{local_date},{local_date}", "no_paginate": 1},
        headers=store_headers(install_store_id),
    )
    resp.raise_for_status()
    bills = resp.json().get("data", [])

    if not bills:
        return  # nothing sold today — skip rather than send an empty summary

    payload = {"total": sum(bill["total"] for bill in bills), "bill_count": len(bills), "date": local_date}

    async with pool.acquire() as conn:
        matches = await match_recipients(conn, merchant_id, catalog.SALE_DAILY_SUMMARY, payload)

    for rule_id, recipient in matches:
        for channel in recipient.channels:
            await push(
                SendJob(
                    merchant_id=merchant_id,
                    rule_id=rule_id,
                    recipient_id=recipient.recipient_id,
                    channel=channel,
                    event_type=catalog.SALE_DAILY_SUMMARY,
                    payload=payload,
                )
            )
