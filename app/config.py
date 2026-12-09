"""Cấu hình app — đọc từ biến môi trường / file .env.

File .env thật KHÔNG commit (xem .gitignore); mẫu ở .env.example.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    database_url: str = (
        "postgresql+asyncpg://marubatsu:marubatsu@localhost:5432/marubatsu"
    )
    secret_key: str = "change-me"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7


settings = Settings()
