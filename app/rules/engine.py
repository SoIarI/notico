import operator
from typing import Any

import asyncpg

from app.rules.repository import MatchedRecipient, get_enabled_rules

_OPERATORS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
}


def condition_matches(condition: dict[str, Any], payload: dict[str, Any]) -> bool:
    """condition shape: { "field": "total", "operator": ">", "threshold": 5000 }
    (Section 5 example omits "field" — defaults to "total" since that's the
    only threshold-style field in the current event catalog).
    """
    if not condition:
        return True  # no condition configured -> rule fires on every occurrence

    field = condition.get("field", "total")
    op = _OPERATORS.get(condition.get("operator", ">"))
    threshold = condition.get("threshold")

    if op is None or threshold is None or field not in payload:
        return False

    return op(payload[field], threshold)


async def match_recipients(
    conn: asyncpg.Connection, merchant_id: str, event_type: str, payload: dict[str, Any]
) -> list[tuple[str, MatchedRecipient]]:
    """Returns (rule_id, recipient) pairs for every rule+recipient whose
    condition is satisfied by this event's payload.
    """
    rules = await get_enabled_rules(conn, merchant_id, event_type)
    matches: list[tuple[str, MatchedRecipient]] = []
    for rule in rules:
        if condition_matches(rule.condition, payload):
            for recipient in rule.recipients:
                matches.append((rule.rule_id, recipient))
    return matches
