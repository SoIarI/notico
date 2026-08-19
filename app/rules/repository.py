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


async def list_by_merchant(conn: asyncpg.Connection, merchant_id: str) -> list[dict[str, Any]]:
    rows = await conn.fetch(
        "select id, event_type, enabled, condition from notification_rules where merchant_id = $1",
        merchant_id,
    )
    return [dict(row) for row in rows]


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
