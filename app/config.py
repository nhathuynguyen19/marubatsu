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
    # Email thật qua Brevo (để trống = dùng DevMailer, chỉ ghi log).
    brevo_api_key: str = ""
    brevo_sender_email: str = ""
    brevo_sender_name: str = "Marubatsu"
    # URL gốc để tạo link đặt lại mật khẩu trong email.
    app_base_url: str = "http://localhost:8000"
    # URL gốc của trang web (frontend) — link trong email tro ve day
    # (/reset-password), khong phai ve API.
    frontend_base_url: str = "http://localhost:3000"


settings = Settings()
