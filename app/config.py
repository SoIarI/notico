from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str
    ewity_signing_secret: str
    telegram_bot_token: str
    ewity_api_base_url: str  # TODO: confirm real base URL from Ewity developer docs

    send_queue_key: str = "notico:send_queue"


settings = Settings()
