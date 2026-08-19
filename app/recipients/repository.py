from dataclasses import dataclass

import asyncpg


@dataclass
class Recipient:
    id: str
    name: str
    role: str
    telegram_chat_id: str | None
    whatsapp_number: str | None
    viber_id: str | None
    active: bool


async def list_by_merchant(conn: asyncpg.Connection, merchant_id: str) -> list[Recipient]:
    rows = await conn.fetch(
        "select id, name, role, telegram_chat_id, whatsapp_number, viber_id, active "
        "from recipients where merchant_id = $1",
        merchant_id,
    )
    return [Recipient(**row) for row in rows]
