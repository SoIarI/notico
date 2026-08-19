from dataclasses import dataclass

import asyncpg


@dataclass
class Merchant:
    id: str
    ewity_merchant_id: str
    install_store_id: str | None
    business_name: str | None
    plan: str
    active: bool


async def get_by_ewity_id(conn: asyncpg.Connection, ewity_merchant_id: str) -> Merchant | None:
    row = await conn.fetchrow(
        "select id, ewity_merchant_id, install_store_id, business_name, plan, active "
        "from merchants where ewity_merchant_id = $1",
        ewity_merchant_id,
    )
    return Merchant(**row) if row else None


async def provision(
    conn: asyncpg.Connection, ewity_merchant_id: str, install_store_id: str, business_name: str | None
) -> Merchant:
    """Handles app.installed — idempotent so a redelivered webhook is safe."""
    row = await conn.fetchrow(
        """
        insert into merchants (ewity_merchant_id, install_store_id, business_name)
        values ($1, $2, $3)
        on conflict (ewity_merchant_id) do update set active = true, install_store_id = excluded.install_store_id
        returning id, ewity_merchant_id, install_store_id, business_name, plan, active
        """,
        ewity_merchant_id,
        install_store_id,
        business_name,
    )
    return Merchant(**row)


async def deactivate(conn: asyncpg.Connection, ewity_merchant_id: str) -> None:
    """Handles app.uninstalled — stop billing/sending immediately (Section 7)."""
    await conn.execute(
        "update merchants set active = false where ewity_merchant_id = $1",
        ewity_merchant_id,
    )
