"""Application settings, read from environment variables or a .env file."""
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET = "change-me-please-this-default-secret-is-not-safe-for-real-use"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "mysql+pymysql://root:password@localhost:3306/chat_app"
    secret_key: str = DEFAULT_SECRET
    token_expire_minutes: int = 60
    max_message_length: int = 2000
    # At most `rate_limit_messages` messages per `rate_limit_window_seconds` per connection.
    rate_limit_messages: int = 5
    rate_limit_window_seconds: float = 5.0


settings = Settings()
