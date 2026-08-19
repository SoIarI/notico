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

## Resolved by decision

- [x] **`sale.daily_summary`** — built as a scheduled query (not accumulated
      from `bill.created`), per `GET /sales/bills/location/all?q_type=sale&q_created_at=...`
      (`app/reporting/daily_summary.py`, `app/reporting/run.py`). Runs once
      daily at a fixed UTC hour (`DAILY_SUMMARY_HOUR_UTC`) — single-timezone
      assumption (Maldives, UTC+5) since there's no per-merchant timezone
      field; revisit if Notico ever supports merchants outside the Maldives.
- [x] **`pos.offline`** — cut from v1. Constant kept in `app/events/catalog.py`
      for reference only; no polling, no rule support.
- [x] **Reconciliation job** (auto-disable recovery) — deliberately deferred.
      No merchant has hit an auto-disable yet, and the docs' suggested
      approach (reconstruct state from `bill.created`/`payment.*`/
      `register_session.closed` via the Apps API) is speculative until a
      real incident shapes its actual requirements. Revisit if/when one happens.
- [x] **App UI rule/recipient forms** — wired up for real in
      `app/app_ui/routes.py` (`rule_edit`/`rule_save`,
      `recipient_add`/`recipient_edit`/`recipient_save`), backed by
      `rules_repo.upsert_rule` and `recipients_repo.create/update`. Verified
      end-to-end against a real (throwaway) Postgres instance — provisioning
      idempotency, jsonb condition round-tripping, FK-safe rule replacement,
      merchant-scoped recipient updates, and condition matching all pass.
      Scope: one recipient + one channel per rule (native Form schema has no
      multi-select field type, so multi-recipient rules aren't reachable
      from this UI yet, even though the data model supports them). No
      guided onboarding wizard — that was explicitly deferred (see below).

## Scaffolded, not functional (by design)

- [x] **WhatsApp / Viber adapters** — `app/channels/whatsapp.py`,
      `app/channels/viber.py` implement `NotificationAdapter` and are
      registered in the dispatcher's adapter map, so a merchant *can*
      select these channels in the rule form today. Both currently return
      `NotificationResult(success=False, error="... not configured yet")`
      — no Meta Business number/templates for WhatsApp, no partner chosen
      for Viber — so sends land in `notification_log` as a clear failure
      rather than vanishing silently. Turning either on later is a
      one-file change (implement `send()`); nothing in the dispatcher or
      App UI needs to move.

## Still open

- [ ] **`stock.expiring_soon`** — endpoints exist (`listvariantbatches`,
      `liststockbatchesinstock`) but not wired up; only poll merchants with
      batch-tracked products (Phase 1 per roadmap).
- [ ] Bring-your-own WhatsApp number vs. one shared Notico number — product
      decision, not yet needed until Phase 1.
- [ ] Payment rail (BML vs. foreign Stripe entity) + metered vs. flat overage
      billing — needed before Phase 1, not v1.
- [ ] **Onboarding wizard** (Section 7) — deliberately deferred by decision.
      Rules/recipients are functional via raw Form-based CRUD, but there's
      no guided flow and no Telegram deep-link chat_id auto-capture — a
      recipient's `telegram_chat_id` must be entered manually for now.
- [ ] Multi-recipient/multi-channel rules — supported by the data model
      (`rule_recipients` is many-to-many) but not reachable from the App UI;
      would need either a richer field type or a move to `IframeView`
      (Section 8 Phase 3 already flags this as a possible future need).
- [ ] No automated test suite yet — verification so far is targeted
      (signature scheme against the docs' reference implementation, App UI
      form generation, and DB-layer logic against a real throwaway Postgres
      instance), not a committed pytest suite.
- [ ] Developer Portal webhook subscription registration itself (which raw
      events Notico's endpoint is subscribed to) is a portal config step,
      not code — needs doing once a public URL exists to register.
- [ ] **Real backend deployment.** https://soiari.github.io/notico/ is a
      static placeholder (GitHub Pages) — it exists only so there's a
      public HTTPS URL to type into the Developer Portal during
      development. It cannot actually receive webhooks or serve the App
      UI. The real FastAPI service still needs real hosting + a real
      Postgres/Redis before anything is functionally live.
