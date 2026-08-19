from abc import ABC, abstractmethod


class BillingProvider(ABC):
    @abstractmethod
    async def create_customer(self, merchant_id: str) -> str: ...

    @abstractmethod
    async def create_subscription(self, merchant_id: str, plan: str) -> str: ...

    @abstractmethod
    async def record_usage(self, merchant_id: str, channel: str, cost_cents: int) -> None: ...

    @abstractmethod
    async def get_subscription_status(self, merchant_id: str) -> str: ...
