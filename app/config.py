"""Cấu hình app — đọc từ biến môi trường / file .env.

File .env thật KHÔNG commit (xem .gitignore); mẫu ở .env.example.
"""

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    database_url: str = (
        "postgresql+asyncpg://marubatsu:marubatsu@localhost:5432/marubatsu"
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, v):
        """Chuẩn hóa scheme DB: Supabase/Koyeb cấp URL dạng
        `postgresql://...` — SQLAlchemy hiểu đó là driver psycopg
        (không có trong requirements) nên app crash
        `ModuleNotFoundError: No module named 'psycopg'` (Koyeb 14:37).
        Đổi đúng đầu chuỗi thành `postgresql+asyncpg://`; URL đã có
        `+asyncpg` thì giữ nguyên, scheme khác không động vào."""
        if isinstance(v, str) and v.startswith("postgresql://"):
            return "postgresql+asyncpg://" + v[len("postgresql://"):]
        return v
    secret_key: str = "change-me"

    @model_validator(mode="after")
    def _require_strong_secret_in_production(self):
        """Production phải đặt SECRET_KEY >= 32 ký tự, chặn ngay lúc
        khởi động thay vì để mỗi request xác thực trả 500 (A115)."""
        if self.app_env == "production" and len(self.secret_key) < 32:
            raise ValueError(
                "SECRET_KEY phải dài ít nhất 32 ký tự ở production."
            )
        return self
    # V41 Manager: khóa mã hóa TOTP secret, tách khỏi DB/bản sao
    # lưu. Production bắt buộc đặt TOTP_ENCRYPTION_KEY riêng;
    # dev/test suy ra từ secret_key để chạy local.
    totp_encryption_key: str = ""
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7
    bcrypt_rounds: int = 11
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    r2_public_base_url: str = ""
    r2_endpoint: str = ""
    r2_public_url: str = ""
    r2_avatar_quota_bytes: int = 9 * 1024 * 1024 * 1024

    @field_validator(
        "r2_account_id",
        "r2_access_key_id",
        "r2_secret_access_key",
        "r2_bucket",
        "r2_public_base_url",
        "r2_endpoint",
        "r2_public_url",
        mode="before",
    )
    @classmethod
    def _strip_r2_env(cls, v):
        """Env R2 thừa khoảng trắng làm SigV4/URL sai -> R2 400."""
        return v.strip() if isinstance(v, str) else v
    # URL gốc để tạo link đặt lại mật khẩu trong email.
    app_base_url: str = "http://localhost:8000"
    # URL gốc của trang web (frontend) — link trong email tro ve day
    # (/reset-password), khong phai ve API.
    frontend_base_url: str = "http://localhost:3000"
    # SEO/crawler (app/seo.py): ma xac minh Google Search Console /
    # Bing Webmaster + khoa IndexNow. De trong = khong chen meta /
    # khong phuc vu file khoa. Gia tri that dat o env production.
    google_site_verification: str = ""
    bing_site_verification: str = ""
    indexnow_key: str = ""
    # --- Email SMTP (Gmail — gửi mail xác minh + đặt lại mật khẩu) ---
    # Chưa đặt đủ smtp_user + smtp_password thì app dùng DevMailer
    # (chỉ ghi log, không gửi thật) — xem app/routers/deps.py.
    # SMTP_PASSWORD là mật khẩu ứng dụng Gmail, KHÔNG phải mật khẩu
    # đăng nhập Gmail; điền vào .env THẬT, không commit.
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""

    @property
    def database_connect_args(self) -> dict:
        """Tham số kết nối thêm cho engine — dùng chung cho app/db.py
        và alembic/env.py.
        - SSL: chỉ bật khi DB là Supabase (pooler/direct của Supabase
          bắt buộc SSL); DB dev local trên laptop/VM không cần SSL.
          Dùng ssl="require" (mã hóa, không xác minh chứng chỉ — đúng
          chế độ sslmode=require mà Supabase ghi trong chuỗi kết nối
          của họ), KHÔNG dùng ssl=True: True tương đương verify-full,
          xác minh chặt theo CA hệ thống nên bị từ chối vì chuỗi chứng
          chỉ của pooler Supabase có chứng chỉ tự ký (đã gặp lỗi
          SSLCertVerificationError khi chạy thật 15:02).
        - statement_cache_size=0: tắt cache prepared statement của
          asyncpg — bắt buộc khi chạy qua PgBouncer transaction pooler
          (Supabase cổng 6543): pooler không giữ prepared statement
          giữa các transaction, câu lệnh đã prepare trên một kết nối
          server có thể không còn / trùng tên trên kết nối khác, gây
          lỗi 500 gián đoạn (đã duyệt sửa phòng ngừa 10/12 15:50 sau
          vụ phiên đăng nhập). Tắt cache cũng áp cho DB local (chỉ tốn
          chút hiệu năng, không đáng kể ở quy mô này) để hành vi thống
          nhất và alembic chạy cùng một cấu hình.
        """
        args: dict = {"statement_cache_size": 0}
        if "supabase.co" in self.database_url:
            args["ssl"] = "require"
        return args


settings = Settings()
