# Notico — Open Follow-ups

Mirrors architecture doc Section 10, plus engineering gaps found while
scaffolding Phase 0.

## Blocking real usage (confirm against Ewity developer docs)

- [ ] `X-Ewity-Signature` exact format — `app/webhooks/signature.py` assumes
      `sha256=<hex>` prefix; confirm against real docs.
- [ ] `EWITY_API_BASE_URL` and the real path for register-session detail
      (`app/events/normalizer.py::SessionDetailFetcher`) and stock listing
      (`app/polling/stock_poller.py`) — both are placeholder paths.
- [ ] How Ewity locations map to a merchant (`_poll_merchant` needs a real
      location id, not just `ewity_merchant_id`).
- [ ] Envelope shape assumptions (`company.id`, `data.bill`,
      `data.register_session`) — verify field names against real payloads.
- [ ] App UI native-component JSON schema (`app/app_ui/routes.py` tab
      bodies are placeholders shaped from Section 9.2 prose only) and the
      POST action envelope shape (row_action / form submit).

## Product/architecture decisions (Section 10)

- [ ] `sale.daily_summary` — build from accumulated `bill.created` or a
      scheduled query? No implementation yet either way.
- [ ] `stock.expiring_soon` — only poll merchants with batch-tracked
      products; not yet built (Phase 1 per roadmap).
- [ ] `pos.offline` — cut from v1 or build a heartbeat poll? Not started.
- [ ] Bring-your-own WhatsApp number vs. one shared Notico number — decide
      before Phase 1 WhatsApp adapter work.
- [ ] Payment rail (BML vs. foreign Stripe entity) — needed before Phase 1,
      not v1.
- [ ] Metered vs. flat overage billing — decide alongside payment rail.
- [ ] Reconciliation job for the Ewity auto-disable case (webhook receiver
      disabled after sustained failures) — no recovery job exists yet.

## Skeleton gaps to fill before Phase 0 is demo-ready

- [ ] No onboarding wizard yet (Section 7) — recipients/rules are only
      reachable via the raw App UI tabs, no guided flow, no Telegram
      deep-link chat_id capture.
- [ ] No tests yet.
- [ ] Dependency versions in `requirements.txt` are pinned but not yet
      verified against a real `pip install`/lockfile resolution.
