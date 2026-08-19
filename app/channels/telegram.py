import httpx
import asyncpg

from app.channels.base import NotificationAdapter, NotificationResult

TELEGRAM_API_BASE = "https://api.telegram.org"


class TelegramAdapter(NotificationAdapter):
    """Notico's own bot (Section 6) — zero approval lag, zero per-message cost."""

    def __init__(self, bot_token: str, pool: asyncpg.Pool, client: httpx.AsyncClient):
        self._bot_token = bot_token
        self._pool = pool
        self._client = client

    async def send(self, merchant_id: str, recipient_id: str, message: str) -> NotificationResult:
        async with self._pool.acquire() as conn:
            chat_id = await conn.fetchval(
                "select telegram_chat_id from recipients where id = $1 and merchant_id = $2",
                recipient_id,
                merchant_id,
            )

        if not chat_id:
            return NotificationResult(success=False, error="recipient has no linked telegram_chat_id")

        resp = await self._client.post(
            f"{TELEGRAM_API_BASE}/bot{self._bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": message},
        )

        if resp.status_code != 200:
            return NotificationResult(success=False, error=f"telegram api error: {resp.status_code} {resp.text}")

        result = resp.json()["result"]
        return NotificationResult(success=True, provider_message_id=str(result["message_id"]), cost_cents=0)
