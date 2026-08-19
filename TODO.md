# Notico — Open Follow-ups

Mirrors architecture doc Section 10, plus engineering gaps found while
scaffolding Phase 0.

## Resolved against Ewity's real API docs (ewity-api.readme.io)

- [x] `X-Ewity-Signature` format — `t=<unix ts>,v1=<hex hmac_sha256(secret, "{t}.{raw_body}")>`,
      300s replay window. Implemented + unit-verified in `app/webhooks/signature.py`.
- [x] Auth for outbound calls — `Authorization: Bearer <EWITY_APP_API_KEY>` +
      `X-Ewity-Store: <install.store_id>` per request. `app/ewity/client.py`.
      Base URL confirmed: `https://api.ewitypos.com/apps-v1`.
- [x] `merchants.install_store_id` added (migration 0003) — required for the
      `X-Ewity-Store` header, captured from `app.installed`'s `install.store_id`.
- [x] Register session detail — `GET /locations/registers/sessions/{id}`,
      real shape is `data.summaries[]` per payment_type; cash.discrepancy
      uses the `payment_type == "cash"` entry's `expected_closing_amount` /
      `closing_amount` / `difference_amount`. Raw `register_session.closed`
      webhook carries no cash figures at all — the follow-up call is
      mandatory, not optional.
- [x] Stock polling endpoint — `GET /inventories/stocks/location/all?filter=lowStock&no_paginate=1`.
      `all` covers every accessible location, so no per-merchant location
      resolution step is needed. Real fields: `variant.product_id`,
      `variant.product_name`, `count` (not `quantity`).
- [x] `bill.created`/`voided`/`refunded` payload — `data.bill.total`,
      `data.bill.id`; `data.parent_bill` on void/refund. No currency field.
- [x] `app.installed` payload — `data.approved_roles`, `data.scopes_version`.
      `app.uninstalled` — `data.uninstalled_at`.
- [x] `company.id` is a JSON **int**, not a string — cast with `str()` before
      querying `merchants.ewity_merchant_id` (asyncpg is strict about param
      types). Fixed in receiver + App UI routes.
- [x] App UI native-component schema (HeaderView/Table/DetailCard/Form/Banner
      field shapes) and the POST action envelope
      (`{type, action_id, page, tab, values, payload, context}`) — confirmed
      and implemented in `app/app_ui/routes.py`.
- [x] `X-Ewity-Context` claims confirmed: `company`, `install`, `user`, `aud`,
      `exp` (60s), `jti`. Signed with the same secret as `X-Ewity-Signature`
      — no separate secret needed (was previously an assumption, now confirmed).
- [x] Retry/auto-disable — 4 attempts (immediate, +1m, +4m, +8m), auto-disable
      on sustained majority failure, missed events NOT queued, recover via
      "Re-enable" in the portal + reconcile through the Apps API.

## Still open

- [ ] **`sale.daily_summary`** — no source webhook; build from accumulated
      `bill.created` or a scheduled query? Not implemented.
- [ ] **`stock.expiring_soon`** — endpoints exist (`listvariantbatches`,
      `liststockbatchesinstock`) but not wired up; only poll merchants with
      batch-tracked products (Phase 1 per roadmap).
- [ ] **Reconciliation job** — docs confirm "reconcile via the Apps API"
      after an auto-disable/re-enable, using `bill.created` +
      `payment.created`/`reversed` + `register_session.closed` to
      reconstruct state (e.g. `GET /sales/bills/location/{id}?q_register_session_id=…`).
      No implementation yet.
- [ ] **`pos.offline`** — no native signal; cut from v1 or build a heartbeat
      poll? Still undecided, not started.
- [ ] Bring-your-own WhatsApp number vs. one shared Notico number — product
      decision, not yet needed until Phase 1.
- [ ] Payment rail (BML vs. foreign Stripe entity) + metered vs. flat overage
      billing — needed before Phase 1, not v1.
- [ ] App UI **row_action / Form submit handlers** (`rule_edit`,
      `recipient_edit`) are stubbed — they authenticate and ack with a toast
      but don't yet read/write `notification_rules` or `recipients`. Field
      layouts (which condition operators, which channels) need designing.
- [ ] No onboarding wizard yet (Section 7) — no Telegram deep-link chat_id
      capture flow, no WhatsApp opt-in flow.
- [ ] No tests yet.
- [ ] Developer Portal webhook subscription registration itself (which raw
      events Notico's endpoint is subscribed to) is a portal config step,
      not code — needs doing once a public URL exists to register.
