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
        "from recipients where merchant_id = $1 order by name",
        merchant_id,
    )
    return [Recipient(**row) for row in rows]


async def create(
    conn: asyncpg.Connection,
    merchant_id: str,
    name: str,
    role: str,
    telegram_chat_id: str | None,
    whatsapp_number: str | None,
    viber_id: str | None,
) -> Recipient:
    row = await conn.fetchrow(
        """
        insert into recipients (merchant_id, name, role, telegram_chat_id, whatsapp_number, viber_id)
        values ($1, $2, $3, $4, $5, $6)
        returning id, name, role, telegram_chat_id, whatsapp_number, viber_id, active
        """,
        merchant_id,
        name,
        role,
        telegram_chat_id,
        whatsapp_number,
        viber_id,
    )
    return Recipient(**row)


async def update(
    conn: asyncpg.Connection,
    recipient_id: str,
    merchant_id: str,
    name: str,
    role: str,
    telegram_chat_id: str | None,
    whatsapp_number: str | None,
    viber_id: str | None,
    active: bool,
) -> Recipient | None:
    """merchant_id is part of the WHERE clause so one merchant can never
    edit another's recipient by guessing an id.
    """
    row = await conn.fetchrow(
        """
        update recipients
        set name = $3, role = $4, telegram_chat_id = $5, whatsapp_number = $6, viber_id = $7, active = $8
        where id = $1 and merchant_id = $2
        returning id, name, role, telegram_chat_id, whatsapp_number, viber_id, active
        """,
        recipient_id,
        merchant_id,
        name,
        role,
        telegram_chat_id,
        whatsapp_number,
        viber_id,
        active,
    )
    return Recipient(**row) if row else None
