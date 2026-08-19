from fastapi import APIRouter, Header, HTTPException, Request

from app.config import settings
from app.db.client import get_pool
from app.events.catalog import SUBSCRIBED_RAW_EVENTS
from app.events.normalizer import SessionDetailFetcher, normalize
from app.ewity.client import make_client
from app.merchants import repository as merchants_repo
from app.queue.client import SendJob, push
from app.rules.engine import match_recipients
from app.webhooks.signature import InvalidSignature, verify_signature

router = APIRouter()

_http_client = make_client()
_session_detail_fetcher = SessionDetailFetcher(_http_client)


@router.post("/webhooks/ewity")
async def receive_webhook(
    request: Request,
    x_ewity_signature: str = Header(default=""),
    x_ewity_delivery: str = Header(default=""),
    x_ewity_event: str = Header(default=""),
):
    body = await request.body()

    try:
        verify_signature(settings.ewity_signing_secret, body, x_ewity_signature)
    except InvalidSignature as e:
        raise HTTPException(status_code=401, detail=str(e))

    envelope = await request.json()
    raw_event = x_ewity_event or envelope.get("event")
    delivery_id = x_ewity_delivery or envelope.get("id")

    if raw_event not in SUBSCRIBED_RAW_EVENTS:
        # Ack anything we're not subscribed to rather than erroring — a
        # portal misconfiguration shouldn't trip Ewity's failure-retry/
        # auto-disable logic (Section 3).
        return {"status": "ignored"}

    pool = await get_pool()
    async with pool.acquire() as conn:
        # envelope.company.id is a JSON int (confirmed in docs examples);
        # merchants.ewity_merchant_id is text, so normalize to str here —
        # asyncpg is strict about Python type <-> PG column type.
        ewity_merchant_id = str(envelope["company"]["id"])
        install_store_id = envelope["install"]["store_id"]

        inserted = await conn.fetchval(
            """
            insert into webhook_events (ewity_delivery_id, event_type)
            values ($1, $2)
            on conflict (ewity_delivery_id) do nothing
            returning id
            """,
            delivery_id,
            raw_event,
        )
        if inserted is None:
            return {"status": "duplicate"}  # already processed this delivery

        if raw_event == "app.installed":
            await merchants_repo.provision(
                conn, ewity_merchant_id, install_store_id, envelope.get("company", {}).get("name")
            )
            await conn.execute(
                "update webhook_events set processed = true, merchant_id = "
                "(select id from merchants where ewity_merchant_id = $1) where ewity_delivery_id = $2",
                ewity_merchant_id,
                delivery_id,
            )
            return {"status": "ok"}

        if raw_event == "app.uninstalled":
            await merchants_repo.deactivate(conn, ewity_merchant_id)
            await conn.execute(
                "update webhook_events set processed = true where ewity_delivery_id = $1", delivery_id
            )
            return {"status": "ok"}

        merchant = await merchants_repo.get_by_ewity_id(conn, ewity_merchant_id)
        if merchant is None or not merchant.active:
            # No provisioned/active merchant for this delivery — nothing to route to.
            await conn.execute(
                "update webhook_events set processed = true where ewity_delivery_id = $1", delivery_id
            )
            return {"status": "ignored"}

        await conn.execute(
            "update webhook_events set merchant_id = $1 where ewity_delivery_id = $2", merchant.id, delivery_id
        )

        normalized_events = await normalize(
            raw_event, envelope["data"], _session_detail_fetcher, merchant.install_store_id
        )

        for event in normalized_events:
            matches = await match_recipients(conn, merchant.id, event.event_type, event.payload)
            for rule_id, recipient in matches:
                for channel in recipient.channels:
                    await push(
                        SendJob(
                            merchant_id=merchant.id,
                            rule_id=rule_id,
                            recipient_id=recipient.recipient_id,
                            channel=channel,
                            event_type=event.event_type,
                            payload=event.payload,
                        )
                    )

        await conn.execute(
            "update webhook_events set processed = true where ewity_delivery_id = $1", delivery_id
        )

    return {"status": "ok"}
