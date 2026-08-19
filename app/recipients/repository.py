import secrets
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


async def ensure_telegram_link_token(conn: asyncpg.Connection, recipient_id: str) -> str:
    """Idempotent: reuses an existing token, only generates one if missing.
    Hex-only and 32 chars — Telegram's /start deep-link payload only
    allows [A-Za-z0-9_], max 64 chars.
    """
    existing = await conn.fetchval(
        "select telegram_link_token from recipients where id = $1", recipient_id
    )
    if existing:
        return existing

    token = secrets.token_hex(16)
    await conn.execute(
        "update recipients set telegram_link_token = $2 where id = $1", recipient_id, token
    )
    return token


async def link_telegram_by_token(conn: asyncpg.Connection, token: str, chat_id: str) -> Recipient | None:
    """Resolves a /start <token> deep-link click back to a recipient and
    captures their chat_id. One-time use — clears the token on success so
    it can't be replayed against a different chat.
    """
    row = await conn.fetchrow(
        """
        update recipients
        set telegram_chat_id = $2, telegram_link_token = null
        where telegram_link_token = $1
        returning id, name, role, telegram_chat_id, whatsapp_number, viber_id, active
        """,
        token,
        chat_id,
    )
    return Recipient(**row) if row else None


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
