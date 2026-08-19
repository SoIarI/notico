"""Viber adapter (Phase 2, Section 6) — lowest priority. Direct Viber bot
API access is commercial-terms-only, so this requires a paid partner
(Infobip, D7, SMS.to, etc.) that hasn't been selected yet — validate real
Maldives merchant demand before investing partner setup time (Section 6).

Not functional: no partner is wired up, so `settings.viber_partner_api_key`
is a placeholder name only, not a confirmed field for whichever partner
gets picked.

Scaffolded now (interface + registration in dispatcher/worker.py) so
picking a partner later is a one-file change.
"""

import httpx

from app.channels.base import NotificationAdapter, NotificationResult
from app.config import settings


class ViberAdapter(NotificationAdapter):
    def __init__(self, client: httpx.AsyncClient):
        self._client = client

    async def send(self, merchant_id: str, recipient_id: str, message: str) -> NotificationResult:
        if not settings.viber_partner_api_key:
            return NotificationResult(success=False, error="Viber not configured yet (Phase 2 — no partner selected)")

        # TODO Phase 2: once a partner is chosen, look up
        # recipient.viber_id and call that partner's send API here.
        return NotificationResult(success=False, error="Viber adapter not implemented yet (Phase 2)")
