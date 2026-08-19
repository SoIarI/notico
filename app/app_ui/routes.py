"""App UI endpoint (Section 9) — the surface Ewity calls to render Notico's
config UI natively inside the app-details window. One route, two verbs.
Component schema and action envelope confirmed against
https://ewity-api.readme.io/docs/app-ui.
"""

from fastapi import APIRouter, Header, HTTPException, Request

from app.app_ui.auth import decode_context
from app.config import settings
from app.db.client import get_pool
from app.recipients import repository as recipients_repo
from app.rules import repository as rules_repo
from app.webhooks.signature import InvalidSignature, verify_signature

router = APIRouter()


async def _authenticate(request: Request, x_ewity_signature: str, x_ewity_context: str) -> dict:
    body = await request.body()
    try:
        verify_signature(settings.ewity_signing_secret, body, x_ewity_signature)
    except InvalidSignature as e:
        raise HTTPException(status_code=401, detail=str(e))
    return decode_context(x_ewity_context)


@router.get("/app_ui")
async def get_app_ui(
    request: Request,
    page: str = "home",
    tab: str = "overview",
    x_ewity_signature: str = Header(default=""),
    x_ewity_context: str = Header(default=""),
):
    context = await _authenticate(request, x_ewity_signature, x_ewity_context)
    # context.company.id is a JWT-claim int; merchants.ewity_merchant_id is text.
    ewity_merchant_id = str(context["company"]["id"])

    pool = await get_pool()
    async with pool.acquire() as conn:
        merchant = await conn.fetchrow(
            "select id, plan from merchants where ewity_merchant_id = $1", ewity_merchant_id
        )

    if merchant is None:
        raise HTTPException(status_code=404, detail="merchant not provisioned")

    if tab == "overview":
        components = _overview_tab(merchant)
    elif tab == "rules":
        components = await _rules_tab(pool, merchant)
    elif tab == "recipients":
        components = await _recipients_tab(pool, merchant)
    elif tab == "billing":
        components = _billing_tab(merchant)
    else:
        raise HTTPException(status_code=404, detail=f"unknown tab: {tab}")

    return {"version": 1, "components": components}


@router.post("/app_ui")
async def post_app_ui(
    request: Request,
    x_ewity_signature: str = Header(default=""),
    x_ewity_context: str = Header(default=""),
):
    await _authenticate(request, x_ewity_signature, x_ewity_context)
    action = await request.json()
    action_id = action.get("action_id")

    # TODO: real handlers per action_id (rule_edit, recipient_add, etc.)
    # once the rules/recipients Form field layouts are designed. Ack with a
    # toast so the UI doesn't hang, rather than silently no-opping.
    return {"toast": {"tone": "warning", "message": f"'{action_id}' isn't wired up yet"}}


def _overview_tab(merchant) -> list[dict]:
    return [
        {
            "type": "HeaderView",
            "title": "Notico",
            "subtitle": "Business notifications",
            "stats": [{"label": "Plan", "value": merchant["plan"].capitalize()}],
            # TODO: messages-sent-this-period stat once notification_log
            # aggregation is built; Banner for setup warnings (e.g.
            # WhatsApp not verified).
        }
    ]


async def _rules_tab(pool, merchant) -> list[dict]:
    async with pool.acquire() as conn:
        rows = await rules_repo.list_by_merchant(conn, merchant["id"])
    return [
        {
            "type": "Table",
            "title": "Notification rules",
            "columns": [
                {"key": "event_type", "label": "Event"},
                {"key": "enabled", "label": "Enabled"},
            ],
            "rows": [{"event_type": r["event_type"], "enabled": "Yes" if r["enabled"] else "No"} for r in rows],
            "empty_text": "No rules configured yet",
            "row_action": {"type": "app_action", "action_id": "rule_edit"},
        }
    ]


async def _recipients_tab(pool, merchant) -> list[dict]:
    async with pool.acquire() as conn:
        recipients = await recipients_repo.list_by_merchant(conn, merchant["id"])
    return [
        {
            "type": "Table",
            "title": "Recipients",
            "columns": [
                {"key": "name", "label": "Name"},
                {"key": "role", "label": "Role"},
            ],
            "rows": [{"name": r.name, "role": r.role} for r in recipients],
            "empty_text": "No recipients added yet",
            "row_action": {"type": "app_action", "action_id": "recipient_edit"},
        }
    ]


def _billing_tab(merchant) -> list[dict]:
    return [
        {
            "type": "DetailCard",
            "title": "Billing",
            "columns": 2,
            "items": [{"label": "Plan", "value": merchant["plan"].capitalize()}],
            # open_url intentionally absent under StubBillingProvider (Section 9.2).
        }
    ]
