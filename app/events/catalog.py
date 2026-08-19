"""Notico's internal event_type constants — Section 4 of the architecture doc.

The rules engine and adapters only ever see these, never raw Ewity event
names — that mapping lives entirely in normalizer.py.
"""

SALE_LARGE = "sale.large"
SALE_DAILY_SUMMARY = "sale.daily_summary"
STOCK_LOW = "stock.low"
STOCK_OUT = "stock.out"
STOCK_EXPIRING_SOON = "stock.expiring_soon"
SHIFT_CLOSED = "shift.closed"
CASH_DISCREPANCY = "cash.discrepancy"
REFUND_ISSUED = "refund.issued"
DISCOUNT_LARGE = "discount.large"
POS_OFFLINE = "pos.offline"  # cut from v1 (decision: no native signal, not worth a heartbeat poll yet) — kept as a constant only for event_definitions/future reference

# Raw Ewity webhook event names Notico subscribes to in Phase 0
# (Section 8 — app.installed/uninstalled drive provisioning, not the rules engine).
SUBSCRIBED_RAW_EVENTS = {
    "app.installed",
    "app.uninstalled",
    "bill.created",
    "bill.voided",
    "bill.refunded",
    "register_session.closed",
}
