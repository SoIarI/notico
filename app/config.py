from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str
    ewity_signing_secret: str
    telegram_bot_token: str

    # Confirmed via https://ewity-api.readme.io/docs/building-apps —
    # apps-v1 is the API surface for installed apps acting on behalf of a
    # merchant (Authorization: Bearer + X-Ewity-Store per request), as
    # opposed to /platform-v1 which is unauthenticated-install public API.
    ewity_api_base_url: str = "https://api.ewitypos.com/apps-v1"
    ewity_app_api_key: str  # Bearer token, minted in the Developer Portal Credentials tab

    send_queue_key: str = "notico:send_queue"


settings = Settings()
