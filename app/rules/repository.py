from dataclasses import dataclass
from typing import Any

import asyncpg


@dataclass
class MatchedRecipient:
    recipient_id: str
    channels: list[str]
    telegram_chat_id: str | None
    whatsapp_number: str | None
    viber_id: str | None


@dataclass
class MatchedRule:
    rule_id: str
    condition: dict[str, Any]
    recipients: list[MatchedRecipient]


async def list_catalog_with_rules(conn: asyncpg.Connection, merchant_id: str) -> list[dict[str, Any]]:
    """Every event_type in the catalog, left-joined against this merchant's
    configured rule (if any) and its single v1-UI recipient/channel — see
    app_ui/routes.py for why a rule maps to at most one recipient+channel
    through the native Form UI (no multi-select field type available).
    """
    rows = await conn.fetch(
        """
        select distinct on (ed.event_type)
            ed.event_type,
            ed.label,
            r.id as rule_id,
            r.enabled,
            r.condition,
            rc.id as recipient_id,
            rc.name as recipient_name,
            rr.channels
        from event_definitions ed
        left join notification_rules r on r.event_type = ed.event_type and r.merchant_id = $1
        left join rule_recipients rr on rr.rule_id = r.id
        left join recipients rc on rc.id = rr.recipient_id
        order by ed.event_type, rr.channels
        """,
        merchant_id,
    )
    return [dict(row) for row in rows]


async def upsert_rule(
    conn: asyncpg.Connection,
    merchant_id: str,
    event_type: str,
    enabled: bool,
    condition: dict[str, Any],
    recipient_id: str | None,
    channel: str | None,
) -> None:
    """Replaces this merchant's rule for event_type with a fresh one.
    recipient_id=None clears the rule entirely (no point keeping an enabled
    rule with nobody to notify).
    """
    async with conn.transaction():
        old_rule_id = await conn.fetchval(
            "select id from notification_rules where merchant_id = $1 and event_type = $2",
            merchant_id,
            event_type,
        )
        if old_rule_id:
            await conn.execute("delete from rule_recipients where rule_id = $1", old_rule_id)
            await conn.execute("delete from notification_rules where id = $1", old_rule_id)

        if recipient_id is None:
            return

        new_rule_id = await conn.fetchval(
            """
            insert into notification_rules (merchant_id, event_type, enabled, condition)
            values ($1, $2, $3, $4)
            returning id
            """,
            merchant_id,
            event_type,
            enabled,
            condition,
        )
        await conn.execute(
            "insert into rule_recipients (rule_id, recipient_id, channels) values ($1, $2, $3)",
            new_rule_id,
            recipient_id,
            [channel],
        )


async def get_enabled_rules(conn: asyncpg.Connection, merchant_id: str, event_type: str) -> list[MatchedRule]:
    rows = await conn.fetch(
        """
        select
            r.id as rule_id,
            r.condition,
            rr.channels,
            rc.id as recipient_id,
            rc.telegram_chat_id,
            rc.whatsapp_number,
            rc.viber_id
        from notification_rules r
        join rule_recipients rr on rr.rule_id = r.id
        join recipients rc on rc.id = rr.recipient_id
        where r.merchant_id = $1
          and r.event_type = $2
          and r.enabled = true
          and rc.active = true
        """,
        merchant_id,
        event_type,
    )

    rules: dict[str, MatchedRule] = {}
    for row in rows:
        rule = rules.setdefault(
            row["rule_id"],
            MatchedRule(rule_id=row["rule_id"], condition=row["condition"], recipients=[]),
        )
        rule.recipients.append(
            MatchedRecipient(
                recipient_id=row["recipient_id"],
                channels=list(row["channels"]),
                telegram_chat_id=row["telegram_chat_id"],
                whatsapp_number=row["whatsapp_number"],
                viber_id=row["viber_id"],
            )
        )
    return list(rules.values())
