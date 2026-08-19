-- Notico Phase 0 schema. Mirrors architecture doc Section 5.

create table merchants (
  id uuid primary key default gen_random_uuid(),
  ewity_merchant_id text unique not null,
  business_name text,
  billing_customer_id text,        -- provider-agnostic; null under StubBillingProvider
  plan text not null default 'starter',  -- starter | growth | pro
  active bool not null default true,
  created_at timestamptz not null default now()
);

create table subscriptions (
  id uuid primary key default gen_random_uuid(),
  merchant_id uuid not null references merchants(id),
  billing_subscription_id text,    -- provider-agnostic; null under StubBillingProvider
  status text not null default 'active',  -- active | past_due | canceled
  current_period_end timestamptz,
  included_messages int not null default 0,
  overage_rate_cents int not null default 0
);

create table recipients (
  id uuid primary key default gen_random_uuid(),
  merchant_id uuid not null references merchants(id),
  name text not null,
  role text not null,               -- owner | manager | inventory | finance
  telegram_chat_id text,
  whatsapp_number text,
  viber_id text,
  active bool not null default true
);

create table event_definitions (
  event_type text primary key,      -- 'stock.low', 'sale.large', etc.
  label text not null,
  description text,
  default_payload_schema jsonb
);

create table notification_rules (
  id uuid primary key default gen_random_uuid(),
  merchant_id uuid not null references merchants(id),
  event_type text not null references event_definitions(event_type),
  enabled bool not null default true,
  condition jsonb not null default '{}',  -- { "threshold": 5000, "operator": ">" }
  created_at timestamptz not null default now()
);

create table rule_recipients (
  rule_id uuid not null references notification_rules(id),
  recipient_id uuid not null references recipients(id),
  channels text[] not null default '{}',  -- ['telegram','whatsapp']
  primary key (rule_id, recipient_id)
);

-- Webhook dedupe (Ewity retries non-2xx/timeout at 1, 4, 8 min)
create table webhook_events (
  id uuid primary key default gen_random_uuid(),
  ewity_delivery_id text unique not null,  -- X-Ewity-Delivery / envelope.id
  merchant_id uuid references merchants(id),
  event_type text not null,                -- envelope.event, e.g. "bill.created"
  received_at timestamptz not null default now(),
  processed bool not null default false
);

create table notification_log (
  id uuid primary key default gen_random_uuid(),
  merchant_id uuid not null references merchants(id),
  rule_id uuid references notification_rules(id),
  recipient_id uuid references recipients(id),
  channel text not null,
  status text not null default 'queued',  -- queued | sent | delivered | failed
  provider_message_id text,
  cost_cents int not null default 0,
  error text,
  created_at timestamptz not null default now()
);

create index idx_notification_rules_merchant_event on notification_rules(merchant_id, event_type) where enabled;
create index idx_recipients_merchant on recipients(merchant_id) where active;
create index idx_notification_log_merchant on notification_log(merchant_id, created_at desc);

insert into event_definitions (event_type, label, description) values
  ('sale.large', 'Large sale', 'bill.created where data.bill.total exceeds merchant threshold'),
  ('sale.daily_summary', 'Daily sales summary', 'Scheduled rollup of accumulated bill.created events'),
  ('stock.low', 'Stock low', 'Polled stock level under merchant threshold'),
  ('stock.out', 'Stock out', 'Polled stock level at zero'),
  ('stock.expiring_soon', 'Stock expiring soon', 'Batch expiry_date within merchant-configured window'),
  ('shift.closed', 'Shift closed', 'register_session.closed'),
  ('cash.discrepancy', 'Cash discrepancy', 'register_session.closed, expected vs counted beyond tolerance'),
  ('refund.issued', 'Refund issued', 'bill.refunded'),
  ('discount.large', 'Large discount', 'bill.voided beyond configured % or amount'),
  ('pos.offline', 'POS offline', 'Deprioritized for v1 — no native signal');
