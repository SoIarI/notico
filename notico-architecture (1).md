# Notico — Multi-Tenant Notification Addon for Ewity POS
### Architecture & Product Doc — v1

---

## 1. Product Summary

**Notico** is a commercial addon sold to Ewity POS merchants. It sends real-time business notifications (sales, inventory, cash/till, staff activity) to owners and department heads via Telegram, WhatsApp, and Viber, with more channels addable later.

- **Sold separately** from core Ewity plans — its own subscription, billing provider **TBD** (Stripe and PayPal don't operate in the Maldives; Zoho Payments inherits the same restriction. Real candidates are BML's Merchant Portal/IPG or a foreign entity holding a Stripe account — unresolved, see Section 2.2). Billing is deliberately built as a stub/interface so product work isn't blocked on this decision.
- **Multi-tenant from day one** — every merchant configures their own event rules, recipients, and channels independently.
- **Event source: Ewity webhooks** — Ewity's developer portal supports webhook subscriptions for POS events (sales, stock, etc.), so Notico receives events in near real-time with no polling layer and no dependency on Ewity core engineering time.
- **Channel-agnostic core** — Telegram, WhatsApp, Viber are adapters behind one interface; adding Signal/SMS/email/push later is a new adapter, not a rewrite.

---

## 2. Business Model

### 2.1 Plans (proposed starting point)

| Plan | Price | Channels | Included messages/mo | Event rules |
|---|---|---|---|---|
| **Starter** | Free or low-cost hook | Telegram only | Unlimited (free channel) | Up to 3 active rules |
| **Growth** | $/mo | Telegram + WhatsApp | e.g. 500 included | Unlimited rules |
| **Pro** | $/mo | Telegram + WhatsApp + Viber | e.g. 1,500 included | Unlimited rules + multi-recipient routing, daily digest, escalation rules |

Overage billed per message above the included quota, priced above your provider cost (WhatsApp/Viber are not free per-send — Telegram is).

**Rationale:** Telegram-only free/cheap tier removes signup friction and sidesteps WhatsApp's template-approval lag for onboarding. WhatsApp/Viber become the clear paid upgrade once a merchant is hooked.

### 2.2 Billing engine — intentionally left as a stub

Payment rail is unresolved (Section "Open Decisions"), so billing is built as a **swappable interface**, not wired to any specific provider yet. The rest of the product (rules engine, webhooks, adapters, App UI) should not depend on which provider eventually fills this in.

```python
class BillingProvider(ABC):
    @abstractmethod
    async def create_customer(self, merchant_id: str) -> str: ...
    @abstractmethod
    async def create_subscription(self, merchant_id: str, plan: str) -> str: ...
    @abstractmethod
    async def record_usage(self, merchant_id: str, channel: str, cost_cents: int) -> None: ...
    @abstractmethod
    async def get_subscription_status(self, merchant_id: str) -> str: ...

class StubBillingProvider(BillingProvider):
    """No-op / manual-tracking implementation for v1. Every merchant is
    treated as active; usage is still logged to notification_log for later
    reconciliation, but nothing is charged automatically. Swap for a real
    provider (BMLBillingProvider, StripeBillingProvider, etc.) once the
    payment rail is decided — nothing else in the app should need to change."""
```

- `merchants.billing_customer_id` / `subscriptions.billing_subscription_id` (Section 5) are provider-agnostic string columns — don't assume a Stripe-shaped ID.
- Plan enforcement (e.g. Starter can't select WhatsApp) is enforced in the rules engine regardless of billing provider — it reads `merchants.plan`, not payment status, so it works identically under the stub.
- v1 can launch and onboard real merchants immediately under `StubBillingProvider` — usage is tracked, nothing is charged, and a real provider is dropped in once BML (or the alternative) is confirmed, without touching the rest of the system.

---

## 3. System Architecture

```
┌────────────────────┐
│   Ewity POS core      │
└─────────┬───────────┘
          │ POST envelope: {id, event, created_at, company, install, data}
          │ X-Ewity-Signature, X-Ewity-Delivery, X-Ewity-Event
          ▼
┌──────────────────────┐      ┌────────────────────┐
│  Webhook Receiver      │ ---> │  Event Normalizer   │
│ (verify sig, dedupe on │      │  (raw → event_type)  │
│  X-Ewity-Delivery,      │      └─────────┬───────────┘
│  ack 200 fast)          │                ▼
└──────────────────────┘      ┌────────────────────┐
                               │   Rules Engine       │
                               │  (match merchant's    │
                               │   active rules)       │
                               └─────────┬───────────┘
                                          ▼
                               ┌────────────────────┐
                               │   Queue (Redis)      │
                               └─────────┬───────────┘
                                          ▼
                               ┌────────────────────┐
                               │   Dispatcher          │
                               └────┬─────┬─────┬─────┘
                                    ▼     ▼     ▼
                              Telegram WhatsApp Viber
                              Adapter  Adapter  Adapter

┌────────────────────────────────────────────────────┐
│  Narrow polling fallback — ONLY for events with       │
│  no webhook equivalent (stock.low, stock.out,          │
│  stock.expiring_soon, pos.offline). GET /stocks/       │
│  location/{id}?filter=lowStock and the batch-list       │
│  endpoints on an interval. Everything else is           │
│  webhook-driven.                                        │
└────────────────────────────────────────────────────┘
```

**Why a normalizer layer:** Ewity's webhook `data` payload shape differs per event type (`bill.created` vs `register_session.closed` vs a polled stock row) and some events (`register_session.closed`) require a follow-up API call to get the fields Notico's rules actually need (expected vs. counted cash). Normalizing into a consistent internal `event_type` + `payload` schema means the rules engine and adapters never branch on the source shape.

**Why a receiver, not inline processing:** Ewity retries a failing endpoint at 1, 4, and 8 minutes (4 attempts total) and then **auto-disables it** — missed events during a disabled window are not queued, only recoverable by reconciling against the read APIs afterward. The receiver's only job is: verify signature → dedupe on `X-Ewity-Delivery` → push onto the queue → return 200 fast. This keeps the receiver's uptime/latency profile as simple and reliable as possible, since a slow or flaky receiver risks losing events outright, not just delaying them.

**Registration is per-app, not per-merchant.** One webhook URL (registered once in the Ewity developer portal) receives events from every merchant that has Notico installed — the envelope's `company` / `install.store_id` tells you which merchant each delivery belongs to.

---

## 4. Event Catalog (v1)

| Event type | Real Ewity webhook | Trigger condition | Default suggested recipient |
|---|---|---|---|
| `sale.large` | `bill.created` (type=sale) | `data.bill.total` > merchant-configured threshold | Owner |
| `sale.daily_summary` | *(derived)* | Scheduled rollup from accumulated `bill.created` events, not a single webhook | Owner |
| `stock.low` | *(none — polling only)* | `GET /stocks/location/{id}?filter=lowStock`, polled on an interval | Inventory manager |
| `stock.out` | *(none — polling only)* | Same endpoint, quantity = 0 | Inventory manager |
| `stock.expiring_soon` | *(none — polling only)* | Poll `List In-Stock Batches For Stock` (or per-variant batch list) for batch-tracked products, flag `expiry_date` within a merchant-configured window (e.g. 7 days) | Inventory manager |
| `shift.closed` | `register_session.closed` | Fires on close; discrepancy requires a follow-up `GET /locations/registers/sessions/{id}` call for expected vs. counted | Manager |
| `cash.discrepancy` | `register_session.closed` (derived) | Computed from the session-detail follow-up call above, beyond tolerance | Owner, Finance |
| `refund.issued` | `bill.refunded` | Any delivery | Owner |
| `discount.large` | `bill.voided` | `data.bill.total` (negative) beyond configured % or amount | Owner |
| `pos.offline` | *(none — no native signal)* | Deprioritize for v1, or build a heartbeat-based poll if merchants ask for it | Owner / Ewity support |

Each event type has a **merchant-configurable condition** (threshold, %, time window) — this is stored per merchant, not hardcoded, so the same event catalog serves every tenant differently.

`app.installed` / `app.uninstalled` / `app.reauthorized` are not merchant-facing notification events — they drive Notico's own provisioning (Section 7), not the rules engine.

---

## 5. Data Model (Supabase / Postgres)

```sql
-- Tenancy
merchants (
  id uuid pk,
  ewity_merchant_id text unique,   -- link to Ewity core
  business_name text,
  billing_customer_id text,        -- provider-agnostic; null under StubBillingProvider
  plan text,                        -- starter | growth | pro
  created_at timestamptz
)

subscriptions (
  id uuid pk,
  merchant_id uuid fk,
  billing_subscription_id text,    -- provider-agnostic; null under StubBillingProvider
  status text,                      -- active | past_due | canceled
  current_period_end timestamptz,
  included_messages int,
  overage_rate_cents int
)

-- Recipients (owners/dept heads per merchant)
recipients (
  id uuid pk,
  merchant_id uuid fk,
  name text,
  role text,                        -- owner | manager | inventory | finance
  telegram_chat_id text,
  whatsapp_number text,
  viber_id text,
  active bool
)

-- Event definitions (system-wide catalog, not per-merchant)
event_definitions (
  event_type text pk,               -- 'stock.low', 'sale.large', etc.
  label text,
  description text,
  default_payload_schema jsonb
)

-- Per-merchant rule configuration
notification_rules (
  id uuid pk,
  merchant_id uuid fk,
  event_type text fk,
  enabled bool,
  condition jsonb,                  -- { "threshold": 5000, "operator": ">" }
  created_at timestamptz
)

rule_recipients (
  rule_id uuid fk,
  recipient_id uuid fk,
  channels text[]                   -- ['telegram','whatsapp']
)

-- Webhook dedupe (Ewity retries non-2xx/timeout at 1, 4, 8 min)
webhook_events (
  id uuid pk,
  ewity_delivery_id text unique,    -- X-Ewity-Delivery / envelope.id, e.g. "evt_..."
  merchant_id uuid fk,               -- resolved from envelope.company.id
  event_type text,                   -- envelope.event, e.g. "bill.created"
  received_at timestamptz,
  processed bool
)

-- Delivery tracking
notification_log (
  id uuid pk,
  merchant_id uuid fk,
  rule_id uuid fk,
  recipient_id uuid fk,
  channel text,
  status text,                      -- queued | sent | delivered | failed
  provider_message_id text,
  cost_cents int,
  error text,
  created_at timestamptz
)
```

`notification_log.cost_cents` is what feeds the billing/overage engine — every send is a cost event, not just a log line.

---

## 6. Channel Adapters

Same interface as discussed previously, unchanged by the multi-tenancy shift — each adapter call just carries `merchant_id` for provider-credential lookup (some merchants may eventually bring their own WhatsApp Business number).

```python
class NotificationAdapter(ABC):
    @abstractmethod
    async def send(self, merchant_id: str, recipient_id: str, message: str) -> NotificationResult: ...
```

- **Telegram** — Notico's own bot; merchant recipients start a chat with it once during onboarding to link their `telegram_chat_id`. Zero approval lag, zero per-message cost.
- **WhatsApp** — Meta Cloud API, direct integration (not via BSP, given you're building the infra yourself). Requires: dedicated business number, Meta Business verification, pre-approved templates per event type. Budget days for template approval before this channel can go live for any merchant.
- **Viber** — lowest priority. Requires a paid partner (Infobip, D7, SMS.to, etc.) since direct Viber bot API access is now commercial-terms-only. Validate actual merchant demand (Maldives usage) before investing partner setup time.

---

## 7. Merchant Onboarding Flow

1. Merchant installs Notico from the Ewity app marketplace and approves its requested role scopes.
2. `app.installed` webhook fires → Notico provisions the merchant record (`ewity_merchant_id` = `envelope.company.id`, `install.store_id` stored) automatically — no manual linking step needed.
3. Merchant is guided (via the App UI `overview` tab, see Section 9) through billing setup — routed through whichever `BillingProvider` is active; under `StubBillingProvider` this step is a no-op (merchant proceeds directly, nothing charged).
4. Merchant adds recipients (owner, managers) and links each to a channel:
   - Telegram: click a deep link to start chat with Notico bot → auto-captures `chat_id`.
   - WhatsApp: recipient sends opt-in message to your WhatsApp number, or confirms via SMS/OTP link (required — can't cold-message on WhatsApp).
5. Merchant enables event rules from the catalog, sets thresholds, assigns recipients + channels per rule.
6. Events start flowing immediately via the already-registered app-level webhook — no per-merchant subscription step needed (Section 3).
7. If the merchant later uninstalls Notico, `app.uninstalled` fires — deactivate the merchant record and stop billing/sending immediately.

This onboarding flow — especially the WhatsApp opt-in step — is worth building as a guided wizard, since it's the one place merchants will get stuck.

---

## 8. Phased Roadmap

**Phase 0 — Core + Telegram (v1 ship target)**
- Webhook receiver (signature verification, dedupe on `X-Ewity-Delivery`, queue handoff) subscribed to `app.installed`, `app.uninstalled`, `bill.created`, `bill.voided`, `bill.refunded`, `register_session.closed`
- Narrow polling job for `stock.low`/`stock.out` only (no webhook equivalent exists)
- Event normalizer, rules engine, recipients
- App UI endpoint (native components: Overview/Rules/Recipients/Billing tabs)
- Telegram adapter only
- `BillingProvider` interface + `StubBillingProvider` (Section 2.2) — no real charging in v1, usage still logged

**Phase 1 — WhatsApp**
- Meta Cloud API adapter + template approval process
- Payment rail decision resolved (BML vs. foreign entity) and real `BillingProvider` implementation wired in, replacing the stub
- Usage metering + overage billing enforced for real
- Growth/Pro plan tiers unlocked
- `stock.expiring_soon` (batch-tracked products only — poll only for merchants who actually use batch tracking, no point polling for one who doesn't)

**Phase 2 — Viber**
- Partner selection (Infobip/D7/SMS.to) once demand is validated
- Add to Pro plan

**Phase 3 — Polish & scale**
- Daily digest / escalation rules (Pro tier)
- Analytics tab (may justify moving from native components to a self-hosted `IframeView` for richer charts)
- Confirm webhook coverage against the full event catalog (Section 4) — subscribe to each event type as it becomes available; any gap in coverage is the one place a lightweight polling fallback might still be worth adding, scoped narrowly to just that event type

---

## 9. Ewity App UI Integration

Ewity installs apps via a single **App UI endpoint** the app hosts, which Ewity calls to render UI natively inside the app-details window (no iframe required, unless you opt into one). This replaces the standalone merchant portal originally sketched in Section 7.

### 9.1 Decision: native components (confirmed)

Notico's config surface (rules table, recipient form, billing summary) is built entirely with `HeaderView` / `Table` / `Form` / `DetailCard` / `Banner` — no custom frontend to build or host. Revisit an `IframeView` (`layout: fullscreen`) only if a future feature outgrows native components (e.g. rich analytics/charts — see Phase 3).

### 9.2 Proposed tab structure (`page=home`)

| Tab | Contents |
|---|---|
| `overview` | `HeaderView` with usage stats (messages sent, plan, days left) + `Banner` for any setup warnings (e.g. WhatsApp not verified) |
| `rules` | `Table` of event rules (event type, condition, enabled) with `row_action` → modal `Form` to edit threshold/recipients/channels |
| `recipients` | `Table` of linked owners/managers + `Form` (modal) to add a recipient and start their channel-linking flow |
| `billing` | `DetailCard` (plan, quota, usage) + `open_url` action to the active billing provider's portal — link is absent/disabled under `StubBillingProvider` |

### 9.3 Auth & identity — no separate login needed

`X-Ewity-Context` (short-lived signed JWT) carries `company`, `install` (`store_id`/`external_account_id`), and the **acting POS user** on every request. Merchant identity and the "who's configuring this right now" question are both solved by Ewity's own auth — Notico needs no separate merchant login system. `merchants.ewity_merchant_id` in the schema (Section 5) maps directly to `context.company.id`.

### 9.4 New engineering surface

- One route, two verbs: `GET {app_ui_url}?page=home[&tab=key]` (serve UI/tab documents), `POST {app_ui_url}` (handle actions).
- **Must verify on every request, before acting on it:** `X-Ewity-Signature` (HMAC-SHA256, constant-time compare, reject timestamps >5 min old) and `X-Ewity-Context` (HS256 JWT, same signing secret). Query/body context fields are for local debugging only — never trust them directly.
- Signing secret (`whsec_…`) stored server-side as `EWITY_SIGNING_SECRET`, minted when the App UI URL is first saved in the developer portal.
- `Table` caps at 100 rows per document — `notification_log` and any long recipient/rule lists need app-side pagination, not a single dump.

### 9.5 Resolved: webhooks confirmed available

The Ewity developer portal supports webhook subscriptions for the events Notico needs (sales, stock, etc.) — confirmed. Architecture updated throughout this doc: **no polling layer in v1** (Section 3), webhook receiver is the primary event source from Phase 0 onward. Same signing secret and `X-Ewity-Signature` verification used for App UI requests applies to webhook deliveries — one auth code path covers both.

---

## 10. Open Decisions to Revisit

- `sale.daily_summary` has no source webhook — decide whether it's built from accumulated `bill.created` events (simplest, no new infra) or a scheduled query against the bills API at a fixed local time (more accurate but adds a scheduler).
- `stock.expiring_soon` should only be polled for merchants who actually have batch-tracked products — detect this from the catalogue (product `type`/tracking flag) before enabling the rule, rather than polling batch endpoints for every merchant regardless of whether they use the feature.
- Whether `pos.offline` is worth building at all for v1 given there's no native signal — could be cut from the launch catalog and revisited if merchants ask for it.
- Whether merchants can eventually bring their own WhatsApp Business number (multi-tenant credential storage) vs. all routed through one Notico WhatsApp number with per-merchant sender profiles.
- **Payment rail decision** — Stripe, PayPal, and Zoho Payments are all ruled out for a Maldives-registered business (see commercial discussion). Real candidates: BML Merchant Portal/IPG (check whether Ewity already has this integrated for their own billing) vs. a foreign entity holding a Stripe account. This decision only needs to land before Phase 1 — v1 ships on `StubBillingProvider`.
- Metered vs. flat overage billing — decide once a real provider is chosen; metered is more accurate but adds implementation complexity, flat "buy a top-up pack" may be simpler to launch with.
- Daily digest / escalation rules (e.g. "notify manager first, escalate to owner if unacknowledged in 30 min") — Pro-tier feature, not v1 scope.
- Reconciliation strategy for the auto-disable case: if Notico's endpoint gets disabled (sustained failures) and events stop, what's the recovery job that re-syncs against the read APIs once re-enabled?
