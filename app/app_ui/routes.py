"""App UI endpoint (Section 9) — the surface Ewity calls to render Notico's
config UI natively inside the app-details window. One route, two verbs.

The exact native-component JSON schema (HeaderView/Table/Form/DetailCard/
Banner field shapes) isn't in the architecture doc — the tab bodies below
are placeholders shaped from Section 9.2's prose description. TODO: fill
in real component payloads against Ewity's App UI schema docs.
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
    ewity_merchant_id = context["company"]["id"]

    pool = await get_pool()
    async with pool.acquire() as conn:
        merchant = await conn.fetchrow(
            "select id, plan from merchants where ewity_merchant_id = $1", ewity_merchant_id
        )

    if merchant is None:
        raise HTTPException(status_code=404, detail="merchant not provisioned")

    if tab == "overview":
        return _overview_tab(merchant)
    if tab == "rules":
        return await _rules_tab(pool, merchant)
    if tab == "recipients":
        return await _recipients_tab(pool, merchant)
    if tab == "billing":
        return _billing_tab(merchant)

    raise HTTPException(status_code=404, detail=f"unknown tab: {tab}")


@router.post("/app_ui")
async def post_app_ui(
    request: Request,
    x_ewity_signature: str = Header(default=""),
    x_ewity_context: str = Header(default=""),
):
    await _authenticate(request, x_ewity_signature, x_ewity_context)
    # TODO: dispatch on the action payload (row_action / form submit) once
    # the real action envelope shape is confirmed. Placeholder ack for now.
    return {"status": "not_implemented"}


def _overview_tab(merchant) -> dict:
    return {
        "component": "HeaderView",
        "plan": merchant["plan"],
        # TODO: usage stats (messages sent this period, days left),
        # Banner for setup warnings (e.g. WhatsApp not verified).
    }


async def _rules_tab(pool, merchant) -> dict:
    async with pool.acquire() as conn:
        rows = await rules_repo.list_by_merchant(conn, merchant["id"])
    return {"component": "Table", "rows": rows}


async def _recipients_tab(pool, merchant) -> dict:
    async with pool.acquire() as conn:
        recipients = await recipients_repo.list_by_merchant(conn, merchant["id"])
    return {"component": "Table", "rows": [r.__dict__ for r in recipients]}


def _billing_tab(merchant) -> dict:
    return {
        "component": "DetailCard",
        "plan": merchant["plan"],
        # Absent/disabled under StubBillingProvider (Section 9.2).
        "open_url": None,
    }
