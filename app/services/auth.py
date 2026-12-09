"""AuthService — đăng ký / xác minh email / đăng nhập / JWT / refresh /
quên mật khẩu / quản trị user — Marubatsu (Phần 3 §7).

Chỉ làm theo quyết định đã duyệt, không bịa luật mới:
- Đ6: CHẶN đăng nhập tới khi xác minh email xong.
- Đ7: access JWT 15 phút, refresh 7 ngày (trượt), link xác minh 24 giờ,
  link reset 1 giờ.
- Đ8: refresh token ở bảng refresh_tokens riêng (1 dòng / máy).
- Đ9: mật khẩu BCrypt (VARCHAR(60)), token SHA-256 hex (VARCHAR(64)).
- Đ14: mật khẩu tối thiểu 8 ký tự (không yêu cầu hoa/số/ký tự đặc
  biệt); sai 5 lần liên tiếp khóa đăng nhập email đó 15 phút, đếm
  phía server; không log token/secret/mật khẩu.
- Đ15 (sửa đổi): role user/admin trong DB, đưa vào claims JWT; đổi
  role có hiệu lực chậm nhất ở lần refresh sau; admin khóa/mở tài
  khoản qua is_activated; admin không tự khóa/tự hạ cấp mình; luôn
  còn ít nhất 1 admin.
- §7.2: email đã tồn tại vẫn báo "đã gửi link xác minh" như thường
  (không tiết lộ qua giao diện), đồng thời gửi email nhắc tài khoản
  đã tồn tại.
- §7.7: token reset lưu SHA-256 hash + hạn trên users, dùng 1 lần;
  đặt lại xong thu hồi toàn bộ refresh token.

Mail qua ``Mailer`` (Protocol). ``DevMailer`` ghi link ra log +
giữ bản sao trong bộ nhớ để test lấy link — CHỈ dùng local/test;
``BrevoMailer`` gửi thật qua Brevo Transactional API (Phần 5) và
KHÔNG log link/token (Đ14). Router (Phần 5) truyền ``settings.secret_key`` vào đây; các
hằng thời hạn dưới đây lấy từ Đ7, KHÔNG đọc ``settings`` (mặc định
``access_token_expire_minutes = 60`` trong ``app/config.py`` là số cũ,
không áp cho auth).

Đếm lần đăng nhập sai lưu trong bộ nhớ tiến trình
(``LoginAttemptTracker``) — Part 2 không có cột nào cho việc này nên
không thể lưu DB mà không đổi models/migration. Triển khai nhiều
tiến trình sau này cần kho dùng chung (Redis/DB) cho bộ đếm.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal, Protocol
from uuid import UUID, uuid4

import bcrypt
import httpx
import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken, User
from app.repositories.protocols import (
    RefreshTokenRepository,
    UserRepository,
)
from .common import ServiceBase, atomic
from .errors import (
    AccountLockedError,
    AuthenticationError,
    ForbiddenError,
    NotFoundError,
    ServiceError,
    ValidationError,
)

# -- Hằng theo quyết định đã duyệt --------------------------------------
# Đ14: mật khẩu tối thiểu 8 ký tự; BCrypt tối đa 72 byte.
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72
# Đ7: hạn token.
ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7
EMAIL_VERIFY_EXPIRE_HOURS = 24
PASSWORD_RESET_EXPIRE_HOURS = 1
# Đ14: khóa đăng nhập sau 5 lần sai liên tiếp, trong 15 phút.
MAX_FAILED_LOGINS = 5
LOGIN_LOCK_MINUTES = 15
# §7.3/§7.7: token ngẫu nhiên ít nhất 32 byte.
TOKEN_BYTES = 32

ROLES: tuple[str, str] = ("user", "admin")


# -- Hàm thuần -----------------------------------------------------------


def _now(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now


def _sha256_hex(raw: str) -> str:
    """Hash token (SHA-256 hex) — Đ9: tra cứu được theo hash."""
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def _hash_password(password: str) -> str:
    """BCrypt — Đ9. Trả về chuỗi 60 ký tự, vừa cột password_hash."""
    return bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt()
    ).decode("ascii")


def _check_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("ascii")
        )
    except (ValueError, TypeError):
        return False


def _validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(
            f"Mật khẩu tối thiểu {MIN_PASSWORD_LENGTH} ký tự."
        )
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValidationError("Mật khẩu quá dài (tối đa 72 byte).")


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _validate_email(email: str) -> None:
    local, sep, domain = email.partition("@")
    if not sep or not local or "." not in domain:
        raise ValidationError("Email không đúng định dạng.")


def create_access_token(
    *,
    user_id: UUID,
    role: str,
    secret_key: str,
    expires_at: datetime,
    issued_at: datetime | None = None,
) -> str:
    """Access JWT HS256 — claims sub=user_id, roles, iat, exp, jti (§7.3).

    jti (mã riêng mỗi token) là bắt buộc: iat chỉ chính xác tới giây nên
    hai token cấp trong cùng 1 giây mà không có jti sẽ giống hệt nhau
    (HS256 là hàm xác định) — test refresh đã bắt được lỗi này.
    """
    now = _now(issued_at)
    payload = {
        "sub": str(user_id),
        "roles": [role],
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid4()),
    }
    return jwt.encode(payload, secret_key, algorithm="HS256")


def create_email_verification_token(
    *,
    user_id: UUID,
    secret_key: str,
    expires_at: datetime,
    issued_at: datetime | None = None,
) -> str:
    """Link xác minh email — JWT stateless, purpose=email_verify (§7.2).

    Có jti để hai link gửi trong cùng 1 giây không trùng nhau.
    """
    now = _now(issued_at)
    payload = {
        "sub": str(user_id),
        "purpose": "email_verify",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid4()),
    }
    return jwt.encode(payload, secret_key, algorithm="HS256")


def _decode_jwt(token: str, secret_key: str) -> dict:
    try:
        return jwt.decode(token, secret_key, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise AuthenticationError("Link/token đã hết hạn.") from None
    except jwt.InvalidTokenError:
        raise AuthenticationError(
            "Link/token không hợp lệ."
        ) from None


# -- Mailer ---------------------------------------------------------------


class Mailer(Protocol):
    """Gửi email xác minh / đặt lại mật khẩu. Bản thật: BrevoMailer (Phần 5)."""

    async def send_verification(self, *, email: str, token: str) -> None:
        """Gửi link xác minh email (token trong link, hạn 24 giờ)."""
        ...

    async def send_password_reset(self, *, email: str, token: str) -> None:
        """Gửi link đặt lại mật khẩu (token trong link, hạn 1 giờ)."""
        ...

    async def send_account_exists_notice(self, *, email: str) -> None:
        """Nhắc email này đã có tài khoản (§7.2 — không tiết lộ qua
        giao diện, chỉ gửi email)."""
        ...


@dataclass
class SentMail:
    """Một email DevMailer đã "gửi" — test đọc link từ đây."""

    kind: Literal["verification", "password_reset", "account_exists"]
    email: str
    token: str | None
    url: str | None


class DevMailer:
    """Mailer dev — CHỈ local/test.

    Ghi link ra log + giữ bản sao trong ``sent`` để test lấy link xác
    minh/reset. Ghi link vào log là cố ý ở môi trường dev (để test lấy
    được link); mailer SMTP thật (Phần 5) PHẢI gửi mà không log
    link/token (Đ14 cấm log token/secret/mật khẩu).
    """

    def __init__(self, *, base_url: str = "http://localhost:8000") -> None:
        self.base_url = base_url.rstrip("/")
        self.sent: list[SentMail] = []
        self._log = logging.getLogger("marubatsu.auth.dev_mailer")

    async def send_verification(self, *, email: str, token: str) -> None:
        url = f"{self.base_url}/auth/verify-email?token={token}"
        self._log.info("DEV mailer — verification link for %s: %s", email, url)
        self.sent.append(
            SentMail("verification", email, token, url)
        )

    async def send_password_reset(self, *, email: str, token: str) -> None:
        url = f"{self.base_url}/auth/reset-password?token={token}"
        self._log.info("DEV mailer — password reset link for %s: %s", email, url)
        self.sent.append(
            SentMail("password_reset", email, token, url)
        )

    async def send_account_exists_notice(self, *, email: str) -> None:
        self._log.info(
            "DEV mailer — account-exists notice for %s", email
        )
        self.sent.append(SentMail("account_exists", email, None, None))


class BrevoMailer:
    """Mailer thật qua Brevo Transactional API (Phần 5).

    Gửi bằng HTTP API (httpx — đã có trong requirements), không cần
    SMTP. KHÔNG log link/token (Đ14): chỉ log loại mail + địa chỉ
    nhận + messageId Brevo trả về. Lỗi gửi (mạng / Brevo từ chối)
    thì raise ServiceError để @atomic rollback việc tạo user —
    đăng ký thất bại sạch, thử lại sau.
    """

    _API_URL = "https://api.brevo.com/v3/smtp/email"

    def __init__(
        self,
        *,
        api_key: str,
        sender_email: str,
        sender_name: str = "Marubatsu",
        base_url: str = "http://localhost:8000",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key:
            raise ValueError(
                "BREVO_API_KEY chưa đặt "
                "(lấy ở Brevo → SMTP & API → API Keys)."
            )
        if not sender_email:
            raise ValueError(
                "BREVO_SENDER_EMAIL chưa đặt "
                "(địa chỉ đã xác minh trên Brevo)."
            )
        self._api_key = api_key
        self._sender_email = sender_email
        self._sender_name = sender_name
        self.base_url = base_url.rstrip("/")
        self._client = client
        self._log = logging.getLogger("marubatsu.auth.brevo_mailer")

    async def send_verification(self, *, email: str, token: str) -> None:
        url = f"{self.base_url}/auth/verify-email?token={token}"
        await self._send(
            email=email,
            kind="verification",
            subject="Xác minh email — Marubatsu",
            html=(
                "<p>Chào bạn,</p>"
                "<p>Bấm vào link dưới đây để xác minh email và kích hoạt "
                "tài khoản Marubatsu. Link có hiệu lực trong 24 giờ.</p>"
                f'<p><a href="{url}">Xác minh email</a></p>'
                "<p>Nếu bạn không đăng ký Marubatsu thì cứ bỏ qua "
                "email này.</p>"
            ),
            text=(
                "Chào bạn,\n\n"
                "Bấm vào link dưới đây để xác minh email và kích hoạt "
                "tài khoản Marubatsu. Link có hiệu lực trong 24 giờ.\n\n"
                f"{url}\n\n"
                "Nếu bạn không đăng ký Marubatsu thì cứ bỏ qua "
                "email này.\n"
            ),
        )

    async def send_password_reset(self, *, email: str, token: str) -> None:
        url = f"{self.base_url}/auth/reset-password?token={token}"
        await self._send(
            email=email,
            kind="password_reset",
            subject="Đặt lại mật khẩu — Marubatsu",
            html=(
                "<p>Chào bạn,</p>"
                "<p>Bấm vào link dưới đây để đặt lại mật khẩu Marubatsu. "
                "Link có hiệu lực trong 1 giờ.</p>"
                f'<p><a href="{url}">Đặt lại mật khẩu</a></p>'
                "<p>Nếu bạn không yêu cầu đặt lại mật khẩu thì cứ bỏ "
                "qua email này.</p>"
            ),
            text=(
                "Chào bạn,\n\n"
                "Bấm vào link dưới đây để đặt lại mật khẩu Marubatsu. "
                "Link có hiệu lực trong 1 giờ.\n\n"
                f"{url}\n\n"
                "Nếu bạn không yêu cầu đặt lại mật khẩu thì cứ bỏ "
                "qua email này.\n"
            ),
        )

    async def send_account_exists_notice(self, *, email: str) -> None:
        await self._send(
            email=email,
            kind="account_exists",
            subject="Đã có tài khoản Marubatsu với email này",
            html=(
                "<p>Chào bạn,</p>"
                "<p>Ai đó vừa thử đăng ký Marubatsu bằng email này, "
                "nhưng email này đã có tài khoản rồi.</p>"
                "<p>Nếu đó là bạn thì cứ đăng nhập như thường. "
                "Nếu không phải bạn thì cứ bỏ qua email này.</p>"
            ),
            text=(
                "Chào bạn,\n\n"
                "Ai đó vừa thử đăng ký Marubatsu bằng email này, "
                "nhưng email này đã có tài khoản rồi.\n\n"
                "Nếu đó là bạn thì cứ đăng nhập như thường. "
                "Nếu không phải bạn thì cứ bỏ qua email này.\n"
            ),
        )

    async def _send(
        self,
        *,
        email: str,
        kind: str,
        subject: str,
        html: str,
        text: str,
    ) -> None:
        payload = {
            "sender": {"name": self._sender_name, "email": self._sender_email},
            "to": [{"email": email}],
            "subject": subject,
            "htmlContent": html,
            "textContent": text,
        }
        client = self._client or httpx.AsyncClient(timeout=15.0)
        try:
            resp = await client.post(
                self._API_URL,
                headers={
                    "api-key": self._api_key,
                    "accept": "application/json",
                    "content-type": "application/json",
                },
                json=payload,
            )
        except httpx.HTTPError as exc:
            raise ServiceError(
                "Không gửi được email — kiểm tra lại mạng rồi thử lại."
            ) from exc
        finally:
            if self._client is None:
                await client.aclose()
        if resp.status_code not in (200, 201):
            raise ServiceError(
                "Không gửi được email — Brevo từ chối gửi. "
                "Kiểm tra lại API key và địa chỉ gửi đã xác minh."
            )
        try:
            message_id = resp.json().get("messageId")
        except Exception:
            message_id = None
        # Chỉ log loại mail + người nhận + messageId — KHÔNG log
        # link/token (Đ14).
        self._log.info(
            "Brevo mailer — sent %s to %s (messageId=%s)",
            kind,
            email,
            message_id,
        )


# -- Đếm lần đăng nhập sai (Đ14) ------------------------------------------


@dataclass
class _AttemptEntry:
    count: int = 0
    locked_until: datetime | None = None


class LoginAttemptTracker:
    """Đếm lần đăng nhập sai phía server, trong bộ nhớ tiến trình.

    Sai 5 lần liên tiếp → khóa đăng nhập của email đó 15 phút; đăng
    nhập đúng thì reset về 0. Không lưu DB (Part 2 không có cột).
    """

    def __init__(
        self,
        *,
        max_failures: int = MAX_FAILED_LOGINS,
        lock_minutes: int = LOGIN_LOCK_MINUTES,
    ) -> None:
        self._max_failures = max_failures
        self._lock = timedelta(minutes=lock_minutes)
        self._entries: dict[str, _AttemptEntry] = {}

    def is_locked(self, email: str, now: datetime) -> bool:
        entry = self._entries.get(email)
        return (
            entry is not None
            and entry.locked_until is not None
            and now < entry.locked_until
        )

    def record_failure(self, email: str, now: datetime) -> None:
        entry = self._entries.setdefault(email, _AttemptEntry())
        entry.count += 1
        if entry.count >= self._max_failures:
            entry.locked_until = now + self._lock

    def record_success(self, email: str) -> None:
        self._entries.pop(email, None)

    def failures(self, email: str) -> int:
        """Số lần sai liên tiếp hiện tại (dùng cho test)."""
        entry = self._entries.get(email)
        return entry.count if entry is not None else 0


# -- Kiểu trả về -----------------------------------------------------------


@dataclass(frozen=True)
class RegisterResult:
    """Kết quả đăng ký — router luôn báo "đã gửi link xác minh" như
    nhau dù email đã tồn tại (§7.2); ``already_exists`` chỉ để
    service/test biết, không hiện ra giao diện."""

    user_id: UUID | None
    email: str
    already_exists: bool


@dataclass(frozen=True)
class LoginResult:
    """Cặp token sau đăng nhập / refresh thành công."""

    user_id: UUID
    roles: list[str]
    access_token: str
    refresh_token: str
    access_expires_at: datetime
    refresh_expires_at: datetime


@dataclass(frozen=True)
class AccessClaims:
    """Claims giải mã từ access JWT."""

    user_id: UUID
    roles: list[str]
    issued_at: datetime
    expires_at: datetime


# -- Protocol ---------------------------------------------------------------


class AuthService(Protocol):
    """Đăng ký, xác minh email, đăng nhập, JWT, refresh, đăng xuất,
    quên mật khẩu, quản trị user — Phần 3 §7."""

    async def register(
        self,
        *,
        email: str,
        password: str,
        name: str,
        now: datetime | None = None,
    ) -> RegisterResult:
        """Đăng ký tài khoản mới (role 'user', chưa xác minh)."""
        ...

    async def verify_email(
        self, *, token: str, now: datetime | None = None
    ) -> User:
        """Bấm link xác minh → đặt email_verified_at = now."""
        ...

    async def resend_verification(
        self, *, email: str, now: datetime | None = None
    ) -> None:
        """Gửi lại link xác minh (email chưa tồn tại / đã xác minh thì
        im lặng, không tiết lộ)."""
        ...

    async def login(
        self,
        *,
        email: str,
        password: str,
        device_label: str | None = None,
        now: datetime | None = None,
    ) -> LoginResult:
        """Đăng nhập — Đ6 chặn user chưa xác minh; Đ14 khóa 15 phút
        sau 5 lần sai liên tiếp."""
        ...

    async def refresh(
        self,
        *,
        refresh_token: str,
        now: datetime | None = None,
    ) -> LoginResult:
        """Xoay refresh token — cấp cặp token mới, cũ mất hiệu lực
        ngay; hạn mới = lúc refresh + 7 ngày (trượt, Đ7)."""
        ...

    async def logout(self, *, refresh_token: str) -> None:
        """Đăng xuất 1 máy — xóa dòng refresh token của máy đó."""
        ...

    async def logout_everywhere(self, *, user_id: UUID) -> int:
        """Đăng xuất mọi máy — xóa hết dòng refresh của user, trả về
        số phiên đã thu hồi."""
        ...

    async def request_password_reset(
        self, *, email: str, now: datetime | None = None
    ) -> None:
        """Yêu cầu đặt lại mật khẩu — email không tồn tại thì im lặng
        (không tiết lộ)."""
        ...

    async def reset_password(
        self,
        *,
        token: str,
        new_password: str,
        now: datetime | None = None,
    ) -> User:
        """Đặt mật khẩu mới bằng link reset (dùng 1 lần) — xong thu
        hồi toàn bộ refresh token."""
        ...

    async def change_password(
        self,
        *,
        user_id: UUID,
        current_password: str,
        new_password: str,
    ) -> None:
        """Đổi mật khẩu (đã đăng nhập) — xong thu hồi toàn bộ refresh
        token."""
        ...

    async def list_users(
        self,
        *,
        admin_id: UUID,
        offset: int = 0,
        limit: int = 100,
    ) -> list[User]:
        """Admin xem danh sách user (Đ15)."""
        ...

    async def set_user_role(
        self,
        *,
        admin_id: UUID,
        user_id: UUID,
        role: str,
    ) -> User:
        """Admin gán vai trò — không tự hạ cấp mình; luôn còn ít nhất
        1 admin (Đ15)."""
        ...

    async def set_user_activated(
        self,
        *,
        admin_id: UUID,
        user_id: UUID,
        is_activated: bool,
    ) -> User:
        """Admin khóa/mở tài khoản — không tự khóa mình; khóa thì thu
        hồi hết refresh token (Đ15)."""
        ...

    def decode_access_token(self, *, token: str) -> AccessClaims:
        """Giải mã + kiểm tra access JWT (chữ ký, hạn)."""
        ...


class DefaultAuthService(ServiceBase):
    """Bản cài đặt duy nhất — luật §7 chạy ở đây."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        users: UserRepository,
        refresh_tokens: RefreshTokenRepository,
        mailer: Mailer,
        secret_key: str,
        attempts: LoginAttemptTracker | None = None,
    ) -> None:
        if not secret_key or len(secret_key) < 32:
            raise ValueError(
                "secret_key phải dài ít nhất 32 ký tự "
                "(đọc từ biến môi trường, không commit)."
            )
        super().__init__(session)
        self._users = users
        self._refresh_tokens = refresh_tokens
        self._mailer = mailer
        self._secret_key = secret_key
        self._attempts = attempts or LoginAttemptTracker()

    # -- Đăng ký + xác minh -------------------------------------------------

    @atomic
    async def register(
        self,
        *,
        email: str,
        password: str,
        name: str,
        now: datetime | None = None,
    ) -> RegisterResult:
        ts = _now(now)
        email = _normalize_email(email)
        _validate_email(email)
        _validate_password(password)
        if not name.strip():
            raise ValidationError("Tên không được để trống.")
        existing = await self._users.get_by_email(
            email, include_deleted=True, include_inactive=True
        )
        if existing is not None:
            # §7.2: không tiết lộ email đã có tài khoản — chỉ gửi
            # email nhắc, router vẫn báo "đã gửi link xác minh".
            await self._mailer.send_account_exists_notice(email=email)
            return RegisterResult(
                user_id=None, email=email, already_exists=True
            )
        user = User(
            email=email,
            password_hash=_hash_password(password),
            name=name.strip(),
            role="user",
            email_verified_at=None,
            is_deleted=False,
            is_activated=True,
        )
        await self._users.add(user)
        token = create_email_verification_token(
            user_id=user.id,
            secret_key=self._secret_key,
            expires_at=ts + timedelta(hours=EMAIL_VERIFY_EXPIRE_HOURS),
            issued_at=ts,
        )
        await self._mailer.send_verification(email=email, token=token)
        return RegisterResult(
            user_id=user.id, email=email, already_exists=False
        )

    @atomic
    async def verify_email(
        self, *, token: str, now: datetime | None = None
    ) -> User:
        claims = _decode_jwt(token, self._secret_key)
        if claims.get("purpose") != "email_verify":
            raise AuthenticationError(
                "Link không phải link xác minh email."
            )
        try:
            user_id = UUID(str(claims["sub"]))
        except (KeyError, ValueError, AttributeError):
            raise AuthenticationError(
                "Link xác minh không hợp lệ."
            ) from None
        user = await self._users.get_by_id(
            user_id, include_inactive=True
        )
        if user is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if user.email_verified_at is None:
            user.email_verified_at = _now(now)
            await self._users.update(user)
        return user

    @atomic
    async def resend_verification(
        self, *, email: str, now: datetime | None = None
    ) -> None:
        ts = _now(now)
        user = await self._users.get_by_email(
            _normalize_email(email), include_inactive=True
        )
        if user is None or user.email_verified_at is not None:
            return None
        token = create_email_verification_token(
            user_id=user.id,
            secret_key=self._secret_key,
            expires_at=ts + timedelta(hours=EMAIL_VERIFY_EXPIRE_HOURS),
            issued_at=ts,
        )
        await self._mailer.send_verification(email=user.email, token=token)
        return None

    # -- Đăng nhập / refresh / đăng xuất -------------------------------------

    @atomic
    async def login(
        self,
        *,
        email: str,
        password: str,
        device_label: str | None = None,
        now: datetime | None = None,
    ) -> LoginResult:
        ts = _now(now)
        email = _normalize_email(email)
        if self._attempts.is_locked(email, ts):
            raise AccountLockedError(
                "Đăng nhập bị khóa tạm thời sau nhiều lần sai — "
                "thử lại sau 15 phút."
            )
        user = await self._users.get_by_email(
            email, include_inactive=True
        )
        if user is None:
            # Không tiết lộ "email chưa tồn tại" (§7.3).
            self._attempts.record_failure(email, ts)
            raise AuthenticationError("Email hoặc mật khẩu không đúng.")
        if user.is_activated is False:
            raise AccountLockedError(
                "Tài khoản đã bị khóa — liên hệ quản trị viên."
            )
        if not _check_password(password, user.password_hash):
            self._attempts.record_failure(email, ts)
            raise AuthenticationError("Email hoặc mật khẩu không đúng.")
        if user.email_verified_at is None:
            # Đ6: chặn đăng nhập tới khi xác minh email.
            raise ForbiddenError(
                "Chưa xác minh email — kiểm tra hộp thư để bấm link "
                "xác minh trước khi đăng nhập."
            )
        self._attempts.record_success(email)
        user.last_login_at = ts
        await self._users.update(user)
        return await self._issue_tokens(
            user, device_label=device_label, now=ts
        )

    async def _issue_tokens(
        self,
        user: User,
        *,
        device_label: str | None,
        now: datetime,
    ) -> LoginResult:
        """Cấp cặp token mới + lưu refresh token (chỉ hash, §7.3)."""
        raw_refresh = secrets.token_hex(TOKEN_BYTES)
        access_expires_at = now + timedelta(
            minutes=ACCESS_TOKEN_EXPIRE_MINUTES
        )
        refresh_expires_at = now + timedelta(
            days=REFRESH_TOKEN_EXPIRE_DAYS
        )
        await self._refresh_tokens.add(
            RefreshToken(
                user_id=user.id,
                token_hash=_sha256_hex(raw_refresh),
                device_label=device_label,
                expires_at=refresh_expires_at,
            )
        )
        access_token = create_access_token(
            user_id=user.id,
            role=user.role,
            secret_key=self._secret_key,
            expires_at=access_expires_at,
            issued_at=now,
        )
        return LoginResult(
            user_id=user.id,
            roles=[user.role],
            access_token=access_token,
            refresh_token=raw_refresh,
            access_expires_at=access_expires_at,
            refresh_expires_at=refresh_expires_at,
        )

    @atomic
    async def refresh(
        self,
        *,
        refresh_token: str,
        now: datetime | None = None,
    ) -> LoginResult:
        ts = _now(now)
        row = await self._refresh_tokens.get_by_token_hash(
            _sha256_hex(refresh_token)
        )
        if row is None:
            raise AuthenticationError("Refresh token không hợp lệ.")
        if row.expires_at is not None and row.expires_at <= ts:
            raise AuthenticationError("Refresh token đã hết hạn.")
        user = await self._users.get_by_id(
            row.user_id, include_inactive=True
        )
        if user is None:
            raise AuthenticationError("Refresh token không hợp lệ.")
        if user.is_activated is False:
            raise AccountLockedError(
                "Tài khoản đã bị khóa — liên hệ quản trị viên."
            )
        # Xoay: ghi đè hash + hạn của dòng máy đó (token cũ mất hiệu
        # lực ngay); đọc role mới từ DB để đổi role có hiệu lực chậm
        # nhất ở lần refresh sau (Đ15).
        new_raw, new_expires_at = await self._rotate_refresh(row, now=ts)
        access_expires_at = ts + timedelta(
            minutes=ACCESS_TOKEN_EXPIRE_MINUTES
        )
        access_token = create_access_token(
            user_id=user.id,
            role=user.role,
            secret_key=self._secret_key,
            expires_at=access_expires_at,
            issued_at=ts,
        )
        return LoginResult(
            user_id=user.id,
            roles=[user.role],
            access_token=access_token,
            refresh_token=new_raw,
            access_expires_at=access_expires_at,
            refresh_expires_at=new_expires_at,
        )

    async def _rotate_refresh(
        self, row: RefreshToken, *, now: datetime
    ) -> tuple[str, datetime]:
        """Sinh refresh token mới cho một dòng, trả về (token gốc,
        hạn mới)."""
        raw = secrets.token_hex(TOKEN_BYTES)
        row.token_hash = _sha256_hex(raw)
        row.expires_at = now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
        row.last_used_at = now
        await self._refresh_tokens.update(row)
        return raw, row.expires_at

    @atomic
    async def logout(self, *, refresh_token: str) -> None:
        row = await self._refresh_tokens.get_by_token_hash(
            _sha256_hex(refresh_token)
        )
        if row is not None:
            await self._refresh_tokens.hard_delete(row)
        return None

    @atomic
    async def logout_everywhere(self, *, user_id: UUID) -> int:
        return await self._refresh_tokens.delete_by_user(user_id)

    # -- Quên / đặt lại / đổi mật khẩu ----------------------------------------

    @atomic
    async def request_password_reset(
        self, *, email: str, now: datetime | None = None
    ) -> None:
        ts = _now(now)
        user = await self._users.get_by_email(
            _normalize_email(email), include_inactive=True
        )
        if user is None or user.is_activated is False:
            # Im lặng — không tiết lộ email có tồn tại hay không (§7.7).
            return None
        raw = secrets.token_hex(TOKEN_BYTES)
        user.reset_password_token_hash = _sha256_hex(raw)
        user.reset_password_token_expired_at = ts + timedelta(
            hours=PASSWORD_RESET_EXPIRE_HOURS
        )
        await self._users.update(user)
        await self._mailer.send_password_reset(email=user.email, token=raw)
        return None

    @atomic
    async def reset_password(
        self,
        *,
        token: str,
        new_password: str,
        now: datetime | None = None,
    ) -> User:
        ts = _now(now)
        _validate_password(new_password)
        user = await self._users.get_by_reset_token_hash(
            _sha256_hex(token)
        )
        if user is None:
            raise AuthenticationError("Link đặt lại không hợp lệ.")
        expiry = user.reset_password_token_expired_at
        if expiry is None or expiry <= ts:
            raise AuthenticationError("Link đặt lại đã hết hạn.")
        if not hmac.compare_digest(
            user.reset_password_token_hash or "", _sha256_hex(token)
        ):
            raise AuthenticationError("Link đặt lại không hợp lệ.")
        user.password_hash = _hash_password(new_password)
        user.reset_password_token_hash = None
        user.reset_password_token_expired_at = None
        await self._users.update(user)
        # §7.5: đặt lại mật khẩu xong thu hồi toàn bộ refresh token.
        await self._refresh_tokens.delete_by_user(user.id)
        return user

    @atomic
    async def change_password(
        self,
        *,
        user_id: UUID,
        current_password: str,
        new_password: str,
    ) -> None:
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if not _check_password(current_password, user.password_hash):
            raise AuthenticationError("Mật khẩu hiện tại không đúng.")
        _validate_password(new_password)
        user.password_hash = _hash_password(new_password)
        await self._users.update(user)
        # §7.5: đổi mật khẩu xong thu hồi toàn bộ refresh token.
        await self._refresh_tokens.delete_by_user(user.id)
        return None

    # -- Quản trị user (Đ15) --------------------------------------------------

    async def _require_admin(self, admin_id: UUID) -> User:
        admin = await self._users.get_by_id(
            admin_id, include_inactive=True
        )
        if admin is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if admin.role != "admin":
            raise ForbiddenError("Chỉ admin mới được làm việc này.")
        return admin

    async def _other_admin_exists(self, exclude_id: UUID) -> bool:
        admins = [
            u
            for u in await self._users.list(
                limit=1000, include_inactive=True
            )
            if u.role == "admin" and u.id != exclude_id
        ]
        return len(admins) > 0

    async def list_users(
        self,
        *,
        admin_id: UUID,
        offset: int = 0,
        limit: int = 100,
    ) -> list[User]:
        await self._require_admin(admin_id)
        return await self._users.list(
            offset=offset, limit=limit, include_inactive=True
        )

    @atomic
    async def set_user_role(
        self,
        *,
        admin_id: UUID,
        user_id: UUID,
        role: str,
    ) -> User:
        if role not in ROLES:
            raise ValidationError("Vai trò chỉ là 'user' hoặc 'admin'.")
        admin = await self._require_admin(admin_id)
        target = await self._users.get_by_id(
            user_id, include_inactive=True
        )
        if target is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if target.id == admin.id:
            raise ForbiddenError(
                "Admin không được tự hạ vai trò của chính mình."
            )
        if (
            role == "user"
            and target.role == "admin"
            and not await self._other_admin_exists(target.id)
        ):
            raise ForbiddenError("Luôn phải còn ít nhất 1 admin.")
        target.role = role
        await self._users.update(target)
        return target

    @atomic
    async def set_user_activated(
        self,
        *,
        admin_id: UUID,
        user_id: UUID,
        is_activated: bool,
    ) -> User:
        admin = await self._require_admin(admin_id)
        target = await self._users.get_by_id(
            user_id, include_inactive=True
        )
        if target is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if target.id == admin.id:
            raise ForbiddenError(
                "Admin không được tự khóa tài khoản của chính mình."
            )
        if (
            not is_activated
            and target.role == "admin"
            and not await self._other_admin_exists(target.id)
        ):
            raise ForbiddenError("Luôn phải còn ít nhất 1 admin.")
        target.is_activated = is_activated
        await self._users.update(target)
        if not is_activated:
            # Đ15: tài khoản bị khóa thì refresh token bị thu hồi.
            await self._refresh_tokens.delete_by_user(target.id)
        return target

    # -- Giải mã access JWT ----------------------------------------------------

    def decode_access_token(self, *, token: str) -> AccessClaims:
        claims = _decode_jwt(token, self._secret_key)
        try:
            user_id = UUID(str(claims["sub"]))
            roles = list(claims["roles"])
            issued_at = datetime.fromtimestamp(
                claims["iat"], tz=timezone.utc
            )
            expires_at = datetime.fromtimestamp(
                claims["exp"], tz=timezone.utc
            )
        except (KeyError, ValueError, AttributeError, TypeError):
            raise AuthenticationError(
                "Access token không hợp lệ."
            ) from None
        return AccessClaims(
            user_id=user_id,
            roles=roles,
            issued_at=issued_at,
            expires_at=expires_at,
        )


__all__ = [
    "ACCESS_TOKEN_EXPIRE_MINUTES",
    "EMAIL_VERIFY_EXPIRE_HOURS",
    "LOGIN_LOCK_MINUTES",
    "MAX_FAILED_LOGINS",
    "MIN_PASSWORD_LENGTH",
    "PASSWORD_RESET_EXPIRE_HOURS",
    "REFRESH_TOKEN_EXPIRE_DAYS",
    "AccessClaims",
    "AccountLockedError",
    "AuthenticationError",
    "AuthService",
    "BrevoMailer",
    "DefaultAuthService",
    "DevMailer",
    "LoginAttemptTracker",
    "LoginResult",
    "Mailer",
    "RegisterResult",
    "SentMail",
    "create_access_token",
    "create_email_verification_token",
]
