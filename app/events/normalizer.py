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
    install_store_id: str,
) -> list[NormalizedEvent]:
    """raw Ewity envelope.event + envelope.data -> zero or more internal events.

    A single raw event can fan out into more than one internal event type
    (register_session.closed -> shift.closed AND, if a cash summary is
    present, cash.discrepancy) — see Section 4. Field names below are
    confirmed against the real webhook payload examples (bill.total,
    bill.id, register_session.id — no bill.currency field exists).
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

        detail = await fetch_session_detail(session["id"], install_store_id)
        cash_summary = next(
            (s for s in detail.get("summaries", []) if s.get("payment_type") == "cash"), None
        )
        if cash_summary is not None:
            events.append(
                NormalizedEvent(
                    catalog.CASH_DISCREPANCY,
                    {
                        "session_id": session["id"],
                        "expected_closing_amount": cash_summary["expected_closing_amount"],
                        "closing_amount": cash_summary["closing_amount"],
                        # abs() so a merchant's ">" threshold catches over- and
                        # under-counts alike, regardless of sign.
                        "discrepancy": abs(cash_summary["difference_amount"]),
                    },
                )
            )
        return events

    return []


class SessionDetailFetcher:
    """Wraps the follow-up GET /locations/registers/sessions/{id} call
    (confirmed path) needed to compute cash.discrepancy — the raw
    register_session.closed webhook carries no cash figures, only session
    metadata. Injected so the normalizer stays testable without a live
    Ewity API.
    """

    def __init__(self, client: httpx.AsyncClient):
        self._client = client

    async def __call__(self, session_id: str, install_store_id: str) -> dict[str, Any]:
        resp = await self._client.get(
            f"/locations/registers/sessions/{session_id}",
            headers={"X-Ewity-Store": install_store_id},
        )
        resp.raise_for_status()
        return resp.json()["data"]
