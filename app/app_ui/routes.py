"""App UI endpoint (Section 9) — the surface Ewity calls to render Notico's
config UI natively inside the app-details window. One route, two verbs.
Component schema and action envelope confirmed against
https://ewity-api.readme.io/docs/app-ui.

Rule editing is deliberately one-recipient-one-channel per event type: the
native Form schema has no multi-select field type, so there's no clean way
to assign several recipients/channels to one rule through this UI. Editing
a rule replaces its assignment outright (app/rules/repository.py::upsert_rule).
Multi-recipient rules still work at the data-model level (rule_recipients
is many-to-many) — just not reachable from this UI yet.

event_type -> action_id encodes the record being edited (e.g.
"rule_save:sale.large", "recipient_save:<uuid>|new") instead of relying on
an unconfirmed Form "payload" passthrough field, since only `action_id` is
confirmed to round-trip verbatim in the docs' action envelope example.
"""

from fastapi import APIRouter, Header, HTTPException, Request

from app.app_ui.auth import decode_context
from app.config import settings
from app.db.client import get_pool
from app.events import catalog
from app.recipients import repository as recipients_repo
from app.rules import repository as rules_repo
from app.webhooks.signature import InvalidSignature, verify_signature

router = APIRouter()

# Which events expose a numeric threshold in the rule form, and which
# payload field that threshold compares against (app/rules/engine.py).
# Events not listed here are "any delivery" rules (Section 4) — condition
# is always {}.
THRESHOLD_FIELD = {
    catalog.SALE_LARGE: "total",
    catalog.DISCOUNT_LARGE: "total",
    catalog.CASH_DISCREPANCY: "discrepancy",
    catalog.STOCK_LOW: "quantity",
    catalog.SALE_DAILY_SUMMARY: "total",
}

CHANNEL_OPTIONS = [
    {"value": "telegram", "label": "Telegram"},
    {"value": "whatsapp", "label": "WhatsApp"},
    {"value": "viber", "label": "Viber"},
]
ROLE_OPTIONS = [
    {"value": "owner", "label": "Owner"},
    {"value": "manager", "label": "Manager"},
    {"value": "inventory", "label": "Inventory"},
    {"value": "finance", "label": "Finance"},
]


async def _authenticate(request: Request, x_ewity_signature: str, x_ewity_context: str) -> dict:
    body = await request.body()
    try:
        verify_signature(settings.ewity_signing_secret, body, x_ewity_signature)
    except InvalidSignature as e:
        raise HTTPException(status_code=401, detail=str(e))
    return decode_context(x_ewity_context)


async def _authenticated_merchant(request: Request, x_ewity_signature: str, x_ewity_context: str):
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
    return pool, merchant


@router.get("/app_ui")
async def get_app_ui(
    request: Request,
    page: str = "home",
    tab: str | None = None,
    x_ewity_signature: str = Header(default=""),
    x_ewity_context: str = Header(default=""),
):
    pool, merchant = await _authenticated_merchant(request, x_ewity_signature, x_ewity_context)

    # No `tab` param = the initial page fetch. Ewity wants ONLY the tabs
    # list here (no components) and immediately follows up with a separate
    # request for the first tab's content — confirmed against
    # https://ewity-api.readme.io/docs/app-ui.
    if tab is None:
        async with pool.acquire() as conn:
            onboarded = await _is_onboarded(conn, merchant["id"])
        return {"version": 1, "title": "Notico", "tabs": _tabs(onboarded)}

    if tab == "get_started":
        components = await _get_started_tab(pool, merchant)
    elif tab == "overview":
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
    pool, merchant = await _authenticated_merchant(request, x_ewity_signature, x_ewity_context)
    action = await request.json()
    action_id = action.get("action_id", "")
    base_action_id, _, arg = action_id.partition(":")
    values = action.get("values", {})
    payload = action.get("payload", {})

    async with pool.acquire() as conn:
        if base_action_id == "rule_edit":
            event_type = payload["event_type"]
            recipients = await recipients_repo.list_by_merchant(conn, merchant["id"])
            return {"ui": {"version": 1, "components": [_rule_form(event_type, payload.get("label", event_type), recipients)]}}

        if base_action_id == "rule_save":
            event_type = arg
            enabled = str(values.get("enabled", "true")).lower() == "true"
            recipient_id = values.get("recipient") or None
            channel = values.get("channel") or None

            condition = {}
            if event_type in THRESHOLD_FIELD and values.get("threshold"):
                condition = {
                    "field": THRESHOLD_FIELD[event_type],
                    "operator": values.get("operator", ">"),
                    "threshold": float(values["threshold"]),
                }

            await rules_repo.upsert_rule(conn, merchant["id"], event_type, enabled, condition, recipient_id, channel)
            return {"toast": {"tone": "success", "message": "Rule saved"}, "refresh": True, "close_modal": True}

        if base_action_id == "recipient_add":
            return {"ui": {"version": 1, "components": [_recipient_form("new")]}}

        if base_action_id == "recipient_edit":
            return {"ui": {"version": 1, "components": [_recipient_form(payload["id"])]}}

        if base_action_id == "recipient_save":
            name = values.get("name", "").strip()
            role = values.get("role", "owner")
            telegram_chat_id = values.get("telegram_chat_id") or None
            whatsapp_number = values.get("whatsapp_number") or None
            viber_id = values.get("viber_id") or None

            if not name:
                raise HTTPException(status_code=422, detail="name is required")

            if arg == "new":
                await recipients_repo.create(
                    conn, merchant["id"], name, role, telegram_chat_id, whatsapp_number, viber_id
                )
            else:
                active = str(values.get("active", "true")).lower() == "true"
                updated = await recipients_repo.update(
                    conn, arg, merchant["id"], name, role, telegram_chat_id, whatsapp_number, viber_id, active
                )
                if updated is None:
                    raise HTTPException(status_code=404, detail="recipient not found")

            return {"toast": {"tone": "success", "message": "Recipient saved"}, "refresh": True, "close_modal": True}

    return {"toast": {"tone": "warning", "message": f"'{action_id}' isn't wired up yet"}}


def _tabs(onboarded: bool) -> list[dict]:
    get_started = {"key": "get_started", "label": "Get Started"}
    rest = [
        {"key": "overview", "label": "Overview"},
        {"key": "rules", "label": "Rules"},
        {"key": "recipients", "label": "Recipients"},
        {"key": "billing", "label": "Billing"},
    ]
    # First tab in the list is what Ewity shows immediately on open — lead
    # with the wizard for a brand-new merchant, but don't force an already-
    # onboarded one to land there on every single visit.
    if onboarded:
        return [rest[0], get_started, *rest[1:]]
    return [get_started, *rest]


async def _is_onboarded(conn, merchant_id) -> bool:
    has_recipient = await conn.fetchval("select exists(select 1 from recipients where merchant_id = $1)", merchant_id)
    has_enabled_rule = await conn.fetchval(
        "select exists(select 1 from notification_rules where merchant_id = $1 and enabled = true)", merchant_id
    )
    return bool(has_recipient and has_enabled_rule)


async def _get_started_tab(pool, merchant) -> list[dict]:
    """Section 7's onboarding flow, minus the parts that aren't functional
    yet: no WhatsApp opt-in step (Phase 1 — the adapter isn't live), no
    billing step (no-op under StubBillingProvider, nothing to configure).
    What's left — add a recipient, link Telegram, enable a rule — is real,
    working functionality, just presented as a sequence.
    """
    async with pool.acquire() as conn:
        recipients = await recipients_repo.list_by_merchant(conn, merchant["id"])
        has_enabled_rule = await conn.fetchval(
            "select exists(select 1 from notification_rules where merchant_id = $1 and enabled = true)",
            merchant["id"],
        )
        unlinked = [r for r in recipients if not r.telegram_chat_id]
        link_tokens = {r.id: await recipients_repo.ensure_telegram_link_token(conn, r.id) for r in unlinked}

    components = [{"type": "HeaderView", "title": "Get started", "subtitle": "Three steps to your first Notico alert."}]

    if not recipients:
        components.append(
            {
                "type": "Banner",
                "tone": "info",
                "title": "Step 1: Add a recipient",
                "message": "Add the owner or manager who should get alerts.",
            }
        )
        components.append(
            {
                "type": "HeaderView",
                "title": "No recipients yet",
                "actions": [{"type": "app_action", "action_id": "recipient_add", "label": "Add recipient"}],
            }
        )
        return components

    if unlinked:
        components.append(
            {
                "type": "Banner",
                "tone": "warning",
                "title": "Step 2: Link Telegram",
                "message": "Tap the button for each recipient below to connect their Telegram chat — no chat ID to type in.",
            }
        )
        for r in unlinked:
            components.append(
                {
                    "type": "HeaderView",
                    "title": r.name,
                    "subtitle": f"{r.role.capitalize()} — not linked yet",
                    "actions": [
                        {
                            "type": "open_url",
                            "url": f"https://t.me/{settings.telegram_bot_username}?start={link_tokens[r.id]}",
                            "label": "Link Telegram",
                        }
                    ],
                }
            )
        return components

    if not has_enabled_rule:
        components.append(
            {
                "type": "Banner",
                "tone": "warning",
                "title": "Step 3: Enable a rule",
                "message": "Open the Rules tab and turn on at least one alert (e.g. Large sale) to start receiving notifications.",
            }
        )
        return components

    components.append(
        {
            "type": "Banner",
            "tone": "success",
            "title": "You're all set",
            "message": "Notico is sending alerts. Visit Rules or Recipients any time to adjust who gets notified.",
        }
    )
    return components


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
        catalog_rows = await rules_repo.list_catalog_with_rules(conn, merchant["id"])

    rows = [
        {
            "event_type": r["event_type"],
            "label": r["label"],
            "enabled": "Yes" if r["enabled"] else "No",
            "recipient_name": r["recipient_name"] or "—",
            "channels": ", ".join(r["channels"]) if r["channels"] else "—",
        }
        for r in catalog_rows
    ]

    return [
        {
            "type": "Table",
            "title": "Notification rules",
            "columns": [
                {"key": "label", "label": "Event"},
                {"key": "enabled", "label": "Enabled"},
                {"key": "recipient_name", "label": "Notify"},
                {"key": "channels", "label": "Channel"},
            ],
            "rows": rows,
            "empty_text": "No rules configured yet",
            "row_action": {"type": "app_action", "action_id": "rule_edit"},
        }
    ]


async def _recipients_tab(pool, merchant) -> list[dict]:
    async with pool.acquire() as conn:
        recipients = await recipients_repo.list_by_merchant(conn, merchant["id"])

    return [
        {
            "type": "HeaderView",
            "title": "Recipients",
            "actions": [{"type": "app_action", "action_id": "recipient_add", "label": "Add recipient"}],
        },
        {
            "type": "Table",
            "columns": [
                {"key": "name", "label": "Name"},
                {"key": "role", "label": "Role"},
                {"key": "active", "label": "Active"},
            ],
            "rows": [
                {
                    "id": str(r.id),
                    "name": r.name,
                    "role": r.role,
                    "active": "Yes" if r.active else "No",
                    "telegram_chat_id": r.telegram_chat_id,
                    "whatsapp_number": r.whatsapp_number,
                    "viber_id": r.viber_id,
                }
                for r in recipients
            ],
            "empty_text": "No recipients added yet",
            "row_action": {"type": "app_action", "action_id": "recipient_edit"},
        },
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


def _rule_form(event_type: str, label: str, recipients: list) -> dict:
    fields = [
        {
            "key": "enabled",
            "label": "Enabled",
            "type": "select",
            "required": True,
            "options": [{"value": "true", "label": "Yes"}, {"value": "false", "label": "No"}],
        }
    ]

    if event_type in THRESHOLD_FIELD:
        fields += [
            {
                "key": "operator",
                "label": "Condition",
                "type": "select",
                "required": True,
                "options": [{"value": op, "label": op} for op in (">", ">=", "<", "<=", "==", "!=")],
            },
            {"key": "threshold", "label": "Threshold", "type": "number", "required": True},
        ]

    fields += [
        {
            "key": "recipient",
            "label": "Notify",
            "type": "select",
            "required": True,
            "options": [{"value": str(r.id), "label": r.name} for r in recipients] or [{"value": "", "label": "No recipients yet — add one first"}],
        },
        {"key": "channel", "label": "Channel", "type": "select", "required": True, "options": CHANNEL_OPTIONS},
    ]

    return {
        "type": "Form",
        "title": f"Edit rule: {label}",
        "action_id": f"rule_save:{event_type}",
        "submit_label": "Save",
        "fields": fields,
    }


def _recipient_form(recipient_id: str) -> dict:
    fields = [
        {"key": "name", "label": "Name", "type": "text", "required": True},
        {"key": "role", "label": "Role", "type": "select", "required": True, "options": ROLE_OPTIONS},
        {"key": "telegram_chat_id", "label": "Telegram chat ID", "type": "text", "required": False},
        {"key": "whatsapp_number", "label": "WhatsApp number", "type": "mobile", "required": False},
        {"key": "viber_id", "label": "Viber ID", "type": "text", "required": False},
    ]
    if recipient_id != "new":
        fields.append(
            {
                "key": "active",
                "label": "Active",
                "type": "select",
                "required": True,
                "options": [{"value": "true", "label": "Yes"}, {"value": "false", "label": "No"}],
            }
        )

    return {
        "type": "Form",
        "title": "Add recipient" if recipient_id == "new" else "Edit recipient",
        "action_id": f"recipient_save:{recipient_id}",
        "submit_label": "Save",
        "fields": fields,
    }
