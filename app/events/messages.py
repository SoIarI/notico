from typing import Any

from app.events import catalog

_TEMPLATES = {
    catalog.SALE_LARGE: "Large sale: {total}",
    catalog.SALE_DAILY_SUMMARY: "Daily sales summary ({date}): {total} across {bill_count} bills",
    catalog.STOCK_LOW: "Stock low: {product_name} ({quantity} left)",
    catalog.STOCK_OUT: "Stock out: {product_name}",
    catalog.STOCK_EXPIRING_SOON: "Stock expiring soon: {product_name} on {expiry_date}",
    catalog.SHIFT_CLOSED: "Shift closed (session {session_id})",
    catalog.CASH_DISCREPANCY: "Cash discrepancy on session {session_id}: expected {expected_closing_amount}, counted {closing_amount}",
    catalog.REFUND_ISSUED: "Refund issued: {total}",
    catalog.DISCOUNT_LARGE: "Large discount applied: {total}",
    catalog.POS_OFFLINE: "POS appears offline",
}


def render(event_type: str, payload: dict[str, Any]) -> str:
    template = _TEMPLATES.get(event_type, event_type)
    try:
        return template.format(**payload)
    except KeyError:
        return f"{event_type}: {payload}"
