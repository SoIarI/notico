from dataclasses import dataclass
from typing import Any

import httpx

from app.events import catalog


@dataclass
class NormalizedEvent:
    event_type: str
    payload: dict[str, Any]


async def normalize(
    raw_event: str,
    envelope_data: dict[str, Any],
    fetch_session_detail: "SessionDetailFetcher",
) -> list[NormalizedEvent]:
    """raw Ewity envelope.event + envelope.data -> zero or more internal events.

    A single raw event can fan out into more than one internal event type
    (register_session.closed -> shift.closed AND, if beyond tolerance,
    cash.discrepancy) — see Section 4.
    """
    if raw_event == "bill.created":
        bill = envelope_data["bill"]
        return [NormalizedEvent(catalog.SALE_LARGE, {"total": bill["total"], "bill_id": bill["id"]})]

    if raw_event == "bill.voided":
        bill = envelope_data["bill"]
        return [NormalizedEvent(catalog.DISCOUNT_LARGE, {"total": bill["total"], "bill_id": bill["id"]})]

    if raw_event == "bill.refunded":
        bill = envelope_data["bill"]
        return [NormalizedEvent(catalog.REFUND_ISSUED, {"total": bill["total"], "bill_id": bill["id"]})]

    if raw_event == "register_session.closed":
        session = envelope_data["register_session"]
        events = [NormalizedEvent(catalog.SHIFT_CLOSED, {"session_id": session["id"]})]

        detail = await fetch_session_detail(session["id"])
        expected = detail["expected_cash"]
        counted = detail["counted_cash"]
        events.append(
            NormalizedEvent(
                catalog.CASH_DISCREPANCY,
                {
                    "session_id": session["id"],
                    "expected_cash": expected,
                    "counted_cash": counted,
                    "discrepancy": counted - expected,
                },
            )
        )
        return events

    return []


class SessionDetailFetcher:
    """Wraps the follow-up GET /locations/registers/sessions/{id} call
    (Section 4) needed to compute cash.discrepancy. Injected so the
    normalizer stays testable without a live Ewity API.
    """

    def __init__(self, base_url: str, client: httpx.AsyncClient):
        self._base_url = base_url
        self._client = client

    async def __call__(self, session_id: str) -> dict[str, Any]:
        resp = await self._client.get(f"{self._base_url}/locations/registers/sessions/{session_id}")
        resp.raise_for_status()
        return resp.json()
