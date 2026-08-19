-- Dedup state for the stock.low / stock.out polling fallback (Section 3, 8).
-- Webhook events dedupe on ewity_delivery_id; polled events have no
-- delivery id, so we track "last notified" per (merchant, product, event)
-- to avoid re-alerting every poll cycle for a condition that hasn't changed.

create table poll_alert_state (
  merchant_id uuid not null references merchants(id),
  product_id text not null,
  event_type text not null,          -- 'stock.low' | 'stock.out'
  last_notified_at timestamptz not null default now(),
  primary key (merchant_id, product_id, event_type)
);
