import json
from dataclasses import asdict, dataclass

import redis.asyncio as redis

from app.config import settings


@dataclass
class SendJob:
    merchant_id: str
    rule_id: str
    recipient_id: str
    channel: str
    event_type: str
    payload: dict


_client: redis.Redis | None = None


def get_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.from_url(settings.redis_url)
    return _client


async def push(job: SendJob) -> None:
    await get_client().lpush(settings.send_queue_key, json.dumps(asdict(job)))


async def pop_blocking(timeout_seconds: int = 5) -> SendJob | None:
    """BRPOP off the send queue. Returns None on timeout so the dispatcher
    loop can check for shutdown signals between waits.
    """
    result = await get_client().brpop([settings.send_queue_key], timeout=timeout_seconds)
    if result is None:
        return None
    _, raw = result
    return SendJob(**json.loads(raw))
