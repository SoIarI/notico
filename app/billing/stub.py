from app.billing.base import BillingProvider


class StubBillingProvider(BillingProvider):
    """No-op / manual-tracking implementation for v1 (Section 2.2). Every
    merchant is treated as active; usage is still logged to
    notification_log by the dispatcher regardless of billing provider, but
    nothing is charged automatically here. Swap for a real provider
    (BMLBillingProvider, StripeBillingProvider, etc.) once the payment rail
    is decided — nothing else in the app should need to change.
    """

    async def create_customer(self, merchant_id: str) -> str:
        return f"stub_customer_{merchant_id}"

    async def create_subscription(self, merchant_id: str, plan: str) -> str:
        return f"stub_subscription_{merchant_id}_{plan}"

    async def record_usage(self, merchant_id: str, channel: str, cost_cents: int) -> None:
        return None

    async def get_subscription_status(self, merchant_id: str) -> str:
        return "active"
