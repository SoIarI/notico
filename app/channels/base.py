from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class NotificationResult:
    success: bool
    provider_message_id: str | None = None
    cost_cents: int = 0
    error: str | None = None


class NotificationAdapter(ABC):
    @abstractmethod
    async def send(self, merchant_id: str, recipient_id: str, message: str) -> NotificationResult: ...
