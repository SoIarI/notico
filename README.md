# Notico

Multi-tenant notification addon for Ewity POS. See `notico-architecture (1).md`
for the full architecture/product doc. This is the Phase 0 skeleton per
that doc's Section 8 roadmap: webhook receiver → normalizer → rules engine
→ queue → dispatcher → Telegram adapter, with a stub billing provider.

Repo: https://github.com/SoIarI/notico

**Placeholder public URL:** https://soiari.github.io/notico/ — a static
GitHub Pages page, *not* the actual webhook/App UI endpoint. It exists
only so there's some public HTTPS URL to type into the Ewity Developer
Portal's URL fields during development. It cannot verify signatures,
process webhook deliveries, or serve the App UI — those all require the
real FastAPI service (`app/main.py`) running somewhere with a database and
Redis. Swap this for the real deployment URL once one exists.

## Layout

```
app/
  webhooks/     receiver.py (POST /webhooks/ewity), signature.py (HMAC verify),
                telegram.py (POST /webhooks/telegram — onboarding deep-link capture)
  events/       catalog.py (event_type constants), normalizer.py (raw -> internal),
                messages.py (event -> human text)
  rules/        engine.py (condition matching), repository.py (DB access)
  queue/        client.py (Redis send-queue wrapper)
  dispatcher/   worker.py (standalone process: queue -> adapter -> notification_log)
  channels/     base.py (NotificationAdapter ABC), telegram.py
  billing/      base.py (BillingProvider ABC), stub.py (StubBillingProvider)
  merchants/    repository.py (provisioning on app.installed/uninstalled)
  recipients/   repository.py
  polling/      stock_poller.py (stock.low/out — the only events with no webhook)
  reporting/    daily_summary.py (sale.daily_summary — scheduled query, not webhook-driven)
  ewity/        client.py (outbound apps-v1 client — Bearer + X-Ewity-Store)
  app_ui/       routes.py + auth.py (Ewity App UI endpoint, Section 9; rule/recipient
                CRUD forms live here)
  db/           client.py (asyncpg pool), migrations/ (schema, Section 5)
  main.py       FastAPI app (webhook receiver + App UI)
```

## Running locally

```
python -m venv .venv
.venv/Scripts/activate        # .venv\Scripts\Activate.ps1 on PowerShell
pip install -r requirements.txt
cp .env.example .env           # fill in DATABASE_URL, REDIS_URL, secrets

# apply migrations (psql, or however you manage Supabase migrations)
psql "$DATABASE_URL" -f app/db/migrations/0001_init.sql
psql "$DATABASE_URL" -f app/db/migrations/0002_poll_state.sql
psql "$DATABASE_URL" -f app/db/migrations/0003_install_store_id.sql
psql "$DATABASE_URL" -f app/db/migrations/0004_telegram_link_token.sql

uvicorn app.main:app --reload   # webhook receiver + App UI, port 8000
python -m app.dispatcher.worker # separate process: send-queue consumer
python -m app.polling.run       # separate process: stock.low/out poller (5 min interval)
python -m app.reporting.run     # separate process: sale.daily_summary (once daily)
```

Requires Python 3.11 or 3.12 — `pydantic-core`/`asyncpg` don't yet ship
prebuilt wheels for 3.14 and there's no MSVC toolchain here to build them
from source. Use `py -3.11 -m venv .venv` if your default `python` is newer.

### One-time setup (manual, not code)

- **Ewity Developer Portal** — register your deployed URL as both the
  webhook endpoint and the App UI URL (Section 3, 9.4).
- **Telegram webhook** — after deploying, tell Telegram where to send
  updates for the onboarding deep-link flow:
  ```
  curl "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/setWebhook" \
    -d "url=https://<your-deployed-host>/webhooks/telegram" \
    -d "secret_token=$TELEGRAM_WEBHOOK_SECRET"
  ```

## Status

Phase 0 skeleton — control flow and DB schema are in place, but several
integration details depend on Ewity's real API docs and are marked with
TODOs. See `TODO.md` before treating this as demo-ready.
