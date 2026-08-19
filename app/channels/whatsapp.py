"""WhatsApp adapter (Phase 1, Section 6) — Meta Cloud API, direct
integration rather than through a BSP.

Not functional yet: needs a verified Meta Business number
(WHATSAPP_PHONE_NUMBER_ID / WHATSAPP_ACCESS_TOKEN) and a per-event-type
message template approved by Meta — free-form text can't be sent outside
a customer-initiated 24h session window, so `send()` can't just POST
`message` the way TelegramAdapter does.

Scaffolded now (interface + registration in dispatcher/worker.py) so
turning this on later is a one-file change: implement send() for real,
nothing else in the dispatcher/App UI needs to move.
"""

import httpx

from app.channels.base import NotificationAdapter, NotificationResult
from app.config import settings

GRAPH_API_BASE = "https://graph.facebook.com/v20.0"


class WhatsAppAdapter(NotificationAdapter):
    def __init__(self, client: httpx.AsyncClient):
        self._client = client

    async def send(self, merchant_id: str, recipient_id: str, message: str) -> NotificationResult:
        if not settings.whatsapp_phone_number_id or not settings.whatsapp_access_token:
            return NotificationResult(success=False, error="WhatsApp not configured yet (Phase 1)")

        # TODO Phase 1: look up recipient.whatsapp_number, map event_type to
        # an approved template name + params (can't send `message` as
        # free-form text), POST to
        # f"{GRAPH_API_BASE}/{settings.whatsapp_phone_number_id}/messages",
        # handle template-not-approved / recipient-not-opted-in errors.
        return NotificationResult(success=False, error="WhatsApp adapter not implemented yet (Phase 1)")
