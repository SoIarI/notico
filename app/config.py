from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str
    ewity_signing_secret: str
    telegram_bot_token: str
    telegram_bot_username: str  # for deep links: https://t.me/<username>?start=<token>
    telegram_webhook_secret: str  # verifies X-Telegram-Bot-Api-Secret-Token on incoming updates

    # Confirmed via https://ewity-api.readme.io/docs/building-apps —
    # apps-v1 is the API surface for installed apps acting on behalf of a
    # merchant (Authorization: Bearer + X-Ewity-Store per request), as
    # opposed to /platform-v1 which is unauthenticated-install public API.
    ewity_api_base_url: str = "https://api.ewitypos.com/apps-v1"
    ewity_app_api_key: str  # Bearer token, minted in the Developer Portal Credentials tab

    send_queue_key: str = "notico:send_queue"

    # sale.daily_summary trigger time. Notico is Maldives-only for now
    # (Section 2.1), so a single fixed UTC hour stands in for "merchant's
    # local end of day" — revisit with a per-merchant timezone field if/
    # when merchants outside the Maldives are supported.
    daily_summary_hour_utc: int = 16  # ~21:00 Maldives time (UTC+5)

    # WhatsApp (Phase 1, Section 6) — Meta Cloud API, direct integration.
    # Optional: unset until a business number is verified and templates are
    # approved; the adapter reports "not configured" rather than the app
    # failing to boot.
    whatsapp_phone_number_id: str | None = None
    whatsapp_access_token: str | None = None

    # Viber (Phase 2, Section 6) — requires a paid partner (Infobip, D7,
    # SMS.to); which partner is still undecided, so this is a placeholder
    # name, not a confirmed field.
    viber_partner_api_key: str | None = None


settings = Settings()
