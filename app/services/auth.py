"""AuthService — đăng ký / đăng nhập / JWT / refresh /
quên mật khẩu / quản trị user — Marubatsu (Phần 3 §7).

Chỉ làm theo quyết định đã duyệt, không bịa luật mới:
- Đ6 ĐÃ ĐẢO LẠI (anh quyết 2026-12-10 15:48): xác minh email TRỞ LẠI
  — đăng ký xong gửi email xác minh (link JWT, hạn 24 giờ); bấm link
  thì đặt email_verified_at. Xác minh CHỈ CHẶN ĐĂNG NHẬP (anh chốt
  2026-12-10 16:53) — học/tra cứu vẫn dùng được không cần đăng nhập;
  tài khoản cũ đã có từ trước được backfill xác minh (migration V7)
  nên không bị khóa.
- Đ7: access JWT 60 phút (anh đổi 2026-12-11, từ 15 phút), refresh 7 ngày (trượt), link reset 1 giờ.
- Đ8: refresh token ở bảng refresh_tokens riêng (1 dòng / máy).
- Đ9: mật khẩu BCrypt (VARCHAR(60)), token SHA-256 hex (VARCHAR(64)).
- Đ14: mật khẩu tối thiểu 8 ký tự (không yêu cầu hoa/số/ký tự đặc
  biệt); sai 5 lần liên tiếp khóa đăng nhập email đó 15 phút, đếm
  phía server; không log token/secret/mật khẩu.
- Đ15 (sửa đổi): role user/admin trong DB, đưa vào claims JWT; đổi
  role có hiệu lực chậm nhất ở lần refresh sau; admin khóa/mở tài
  khoản qua is_activated; admin không tự khóa/tự hạ cấp mình; luôn
  còn ít nhất 1 admin.
- §7.2 ĐÃ ĐỔI (anh quyết 2026-12-10): email đã tồn tại thì vẫn
  gửi email nhắc cho chủ email, đồng thời trả lỗi rõ "Email đã
  được sử dụng." (422, mã `email_taken`) để frontend hiện — thay
  cho cách cũ là giấu bằng 201 giả thành công. Chỉ đổi riêng
  POST /auth/register; quên mật khẩu + gửi lại link xác minh vẫn
  giữ thông báo chung (không tiết lộ) — đăng ký là endpoint duy
  nhất tiết lộ, đúng ý anh, đừng "sửa lại" cho đồng bộ.
- §7.7: token reset lưu SHA-256 hash + hạn trên users, dùng 1 lần;
  đặt lại xong thu hồi toàn bộ refresh token.

Cột ``users.email_verified_at`` dùng lại làm mốc đã xác minh (NULL =
chưa xác minh).

Mail qua ``Mailer`` (Protocol) — mail xác minh + đặt lại mật khẩu +
nhắc tài khoản đã tồn tại. ``SmtpMailer`` gửi thật qua Gmail SMTP;
``DevMailer`` ghi link ra log + giữ bản sao trong bộ nhớ để test lấy
link — CHỈ dùng local/test (khi chưa đặt SMTP_USER/SMTP_PASSWORD).
Mailer thật KHÔNG log link/token (Đ14 cấm log token/secret/mật khẩu).
Router (Phần 5) truyền ``settings.secret_key`` và
``settings.access_token_expire_minutes`` vào đây (hạn access token
đọc từ biến môi trường ``ACCESS_TOKEN_EXPIRE_MINUTES``, mặc định
60 phút theo Đ7 đổi 2026-12-11); các hằng thời hạn còn lại lấy
từ Đ7.

Đếm lần đăng nhập sai lưu trong bộ nhớ tiến trình
(``LoginAttemptTracker``) — Part 2 không có cột nào cho việc này nên
không thể lưu DB mà không đổi models/migration. Triển khai nhiều
tiến trình sau này cần kho dùng chung (Redis/DB) cho bộ đếm.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import re
import secrets
import smtplib
import unicodedata
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Literal, Protocol
from uuid import UUID, uuid4

import bcrypt
import jwt
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken, User, UserConsent
from app.repositories.protocols import (
    CustomWordRepository,
    LearningProgressRepository,
    RefreshTokenRepository,
    UserConsentRepository,
    UserRepository,
    UserStudyStateRepository,
)
from . import user_cache
from .common import ServiceBase, atomic
from .errors import (
    AccountLockedError,
    AuthenticationError,
    EmailTakenError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    ServiceError,
    UsernameCooldownError,
    UsernameTakenError,
    ValidationError,
)

# -- Hằng theo quyết định đã duyệt --------------------------------------
# Đ14: mật khẩu tối thiểu 8 ký tự; BCrypt tối đa 72 byte.
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72
# Đ7: hạn token — access đọc từ settings (mặc định 60 phút, Đ7 đổi
# 2026-12-11); refresh 7 ngày.
REFRESH_TOKEN_EXPIRE_DAYS = 7
# Bằng chứng đồng ý khi đăng ký — audit pháp lý (lỗi đỏ, 10/12):
# phiên bản chính sách hiện tại mà form đăng ký hiển thị cho user.
# Client gửi kèm policy_version nó đã hiển thị; không gửi thì server
# dùng bản này. Đổi số này mỗi khi chính sách đổi phiên bản — user
# đồng ý lại thì thêm dòng mới vào bảng user_consents (giữ lịch sử).
CURRENT_POLICY_VERSION = "1.1"
# Mục đích thu thập/sử dụng dữ liệu khi đăng ký — ghi vào bằng chứng
# đồng ý cùng policy_version (không lấy từ client: mục đích là luật
# của server, client chỉ gửi cờ đã đọc + phiên bản đã hiển thị).
CONSENT_PURPOSE_REGISTER = (
    "Đăng ký tài khoản — đồng ý Điều khoản sử dụng và "
    "Chính sách bảo mật"
)
# Grace period cho refresh token vừa xoay (anh chốt 10/12 16:49):
# mã cũ còn xoay tiếp được trong 5 phút thay vì 401 ngay.
REFRESH_TOKEN_GRACE_SECONDS = 300
logger = logging.getLogger("app.auth")
PASSWORD_RESET_EXPIRE_HOURS = 1
# Đ6 (đảo lại 2026-12-10): link xác minh email có hạn 24 giờ.
EMAIL_VERIFY_EXPIRE_HOURS = 24
# Đ14: khóa đăng nhập sau 5 lần sai liên tiếp, trong 15 phút.
MAX_FAILED_LOGINS = 5
LOGIN_LOCK_MINUTES = 15
# Gửi lại link quên mật khẩu: mỗi email chỉ được gửi 1 lần / 2 phút
# (anh yêu cầu 10/12) — chống spam mail, áp dụng cho mọi email kể cả
# email chưa có tài khoản để không lộ email nào tồn tại (§7.7).
PASSWORD_RESET_RESEND_SECONDS = 120
# Audit API spam đợt 2 (15/12/2026): cooldown mail theo email dùng
# chung 2 phút cho resend-verification + mail nhắc trùng email khi
# đăng ký — giới hạn theo IP bị né bằng đổi IP, mail bomb nạn nhân.
EMAIL_MAIL_COOLDOWN_SECONDS = 120
# Trần xoay refresh theo một dòng (máy) trong 15 phút: dùng thật
# ~1 lần/giờ/tab, grace đa tab vài lần; spam token hợp lệ ghi DB +
# audit mỗi lần xoay nên phải có trần theo dòng, không theo IP
# (NAT lớp học nhiều người cùng IP không khóa oan nhau).
REFRESH_ROTATIONS_PER_WINDOW = 30
REFRESH_ROTATION_WINDOW_MINUTES = 15
# §7.3/§7.7: token ngẫu nhiên ít nhất 32 byte.
TOKEN_BYTES = 32

ROLES: tuple[str, str, str] = ("user", "manager", "admin")


def _validate_role(role: str) -> str:
    # Strip nhu enum feedback #826: role thua khoang trang hai dau
    # van la gia tri canonical hop le; hoa thuong/khoang trang ben
    # trong/sai that/None van bi chan, khong noi quyen.
    role = role.strip() if isinstance(role, str) else role
    if role not in ROLES:
        raise ValidationError("Vai trò chỉ là 'user', 'manager' hoặc 'admin'.")
    return role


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


# Chủ tịch hạ bcrypt 12 xuống 11 (11/12): đo checkpw 455ms
# xuống 239ms trên VM, mật khẩu mới cost 11, đăng nhập lại
# nâng cấp hash cũ sang 11.
def _bcrypt_rounds_env() -> int:
    import os

    try:
        return max(4, min(15, int(os.getenv("BCRYPT_ROUNDS", "11"))))
    except ValueError:
        return 11


BCRYPT_ROUNDS = _bcrypt_rounds_env()


def _hash_password(password: str) -> str:
    """BCrypt cost 11 — trả chuỗi 60 ký tự, vừa cột password_hash."""
    return bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt(rounds=BCRYPT_ROUNDS),
    ).decode("ascii")


def _bcrypt_rounds(password_hash: str) -> int | None:
    parts = password_hash.split("$")
    try:
        return int(parts[2])
    except (IndexError, ValueError):
        return None


def _check_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("ascii")
        )
    except (ValueError, TypeError):
        return False


# Giới hạn bcrypt chạy song song (Giám đốc Backend chốt 11/12:
# semaphore 2-4, giữ 1 worker): bcrypt cost 11 ăn CPU, không giới
# hạn thì nhiều login cùng lúc tranh CPU làm mọi request chậm;
# quá giới hạn thì xếp hàng ở event loop, không chiếm thread.
_BCRYPT_CONCURRENCY = 3
_bcrypt_semaphores: dict[int, asyncio.Semaphore] = {}


def _bcrypt_semaphore() -> asyncio.Semaphore:
    """Semaphore theo event loop đang chạy (test chạy nhiều loop
    qua asyncio.run nên không dùng chung 1 semaphore toàn cục)."""
    loop = asyncio.get_running_loop()
    semaphore = _bcrypt_semaphores.get(id(loop))
    if semaphore is None:
        semaphore = asyncio.Semaphore(_BCRYPT_CONCURRENCY)
        _bcrypt_semaphores[id(loop)] = semaphore
    return semaphore


# Hash giả cost 11 cho email không tồn tại: login vẫn chạy checkpw
# đủ thời gian như email thật, tránh lộ email tồn tại qua timing.
_DUMMY_PASSWORD_HASH = (
    "$2b$11$Yj4lrzJ9cb51QC8bbBsEYe2yeC7B.ZzhtoT/mBH7Jle4uFadn.gF2"
)


async def _hash_password_async(password: str) -> str:
    """Hash mật khẩu ở threadpool — bcrypt cost 11 giữ nguyên
    (gensalt mặc định), nhưng chạy đồng bộ trong handler async
    sẽ khóa event loop ~0,5s/lần, chặn mọi request song song."""
    async with _bcrypt_semaphore():
        return await asyncio.to_thread(_hash_password, password)


async def _check_password_async(
    password: str, password_hash: str
) -> bool:
    """Kiểm mật khẩu ở threadpool, cùng lý do _hash_password_async."""
    async with _bcrypt_semaphore():
        return await asyncio.to_thread(
            _check_password, password, password_hash
        )


def _validate_password(password: str) -> None:
    """Luật mật khẩu mới (Giám đốc giao 11/12): 8+ ký tự, có số,
    chữ hoa, chữ thường, ký tự đặc biệt. Áp dụng đăng ký, đổi,
    đặt lại; mật khẩu cũ vẫn đăng nhập được, không kiểm ở login.
    Lỗi nêu rõ mục còn thiếu."""
    missing = []
    if len(password) < MIN_PASSWORD_LENGTH:
        missing.append(f"tối thiểu {MIN_PASSWORD_LENGTH} ký tự")
    if not any(char.isdigit() for char in password):
        missing.append("số")
    if not any(char.isupper() for char in password):
        missing.append("chữ hoa")
    if not any(char.islower() for char in password):
        missing.append("chữ thường")
    if not any(not char.isalnum() for char in password):
        missing.append("ký tự đặc biệt")
    if missing:
        raise ValidationError(
            "Mật khẩu còn thiếu: " + ", ".join(missing) + "."
        )
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValidationError("Mật khẩu quá dài (tối đa 72 byte).")


def _normalize_email(email: str) -> str:
    # NFC nhu cac khoa tra cuu/ghi khac (#811/#812/#814): cot
    # users.email unique va get_by_email so khop nguyen van, nen
    # email co dau dang NFD va NFC phai ve cung mot khoa, neu
    # khong dang ky mot dang/dang nhap dang kia khong khop va hai
    # dang tao duoc hai tai khoan trung email nhin thay.
    return unicodedata.normalize("NFC", email.strip()).lower()


def _validate_email(email: str) -> None:
    # Chi mot @, khong khoang trang noi bo/dieu khien/ky tu dinh
    # dang vo hinh-bidi (category Cf), nhan domain khong rong:
    # truoc day chi kiem co @ va domain chua dau cham nen email
    # "a b@c.d", "a@@c.d", bien the Cf nhin giong het email that
    # van dang ky duoc — khong gui duoc thu xac minh/dat lai va
    # ne unique users.email tach tai khoan trung vo hinh. Email
    # Unicode co dau/fullwidth da chot (#821) giu nguyen.
    local, sep, domain = email.partition("@")
    if (
        not sep
        or not local
        or "@" in domain
        or "." not in domain
        or any(not label for label in domain.split("."))
        or any(
            ch.isspace()
            or ord(ch) < 32
            or ord(ch) == 127
            or unicodedata.category(ch) == "Cf"
            for ch in email
        )
    ):
        raise ValidationError("Email không đúng định dạng.")


# Username (Chủ tịch chốt cuối 11/12 ~16:02): a-z0-9_. dài 3-30, bắt đầu bằng
# chữ hoặc số, KHÔNG chữ hoa; duy nhất không phân biệt hoa thường
# (UNIQUE lower(username) + CHECK định dạng ở DB, V14).
_USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.]{2,29}$")
_USERNAME_INVALID = re.compile(r"[^a-z0-9._]")


def _validate_username(username: str) -> str:
    username = username.strip()
    if not _USERNAME_RE.match(username):
        raise ValidationError(
            "Tên đăng nhập gồm 3–30 ký tự: chữ thường, số, gạch "
            "dưới, dấu chấm; bắt đầu bằng chữ hoặc số."
        )
    return username


def _clean_display_name(name: str | None) -> str | None:
    """Tên hiển thị canonical dùng chung mọi đường ghi users.name.

    NFC như email, gộp mọi khoảng trắng (kể cả tab/xuống dòng/
    NBSP/U+3000) thành một dấu cách, rỗng -> None, chặn ký tự
    điều khiển còn lại, trần 100 ký tự sau chuẩn hóa. Trước đây
    chỉ change_display_name gộp khoảng trắng/chặn điều khiển,
    register/Admin tạo chỉ strip nên cùng một tên nhìn thấy lưu
    hai dạng tùy đường. Ký tự định dạng Unicode (category Cf:
    zero-width, BOM, bidi override/isolate) cũng bị chặn: tên
    hiện ở hồ sơ/xếp hạng nên ký tự vô hình làm hai tên nhìn
    giống hệt nhau lưu khác nhau, bidi còn đảo chiều hiển thị.
    """
    cleaned = " ".join(
        unicodedata.normalize("NFC", name or "").split()
    )
    if any(
        ord(ch) < 32
        or ord(ch) == 127
        or unicodedata.category(ch) == "Cf"
        for ch in cleaned
    ):
        raise ValidationError(
            "Tên hiển thị không chứa ký tự điều khiển."
        )
    if len(cleaned) > 100:
        raise ValidationError("Tên hiển thị tối đa 100 ký tự.")
    return cleaned or None


def _clean_device_label(label: str | None) -> str | None:
    """Nhãn thiết bị canonical trước khi ghi refresh_tokens.

    NFC + gộp khoảng trắng như tên hiển thị, rỗng -> None. Khác
    tên hiển thị ở hai điểm: ký tự điều khiển còn lại bị loại bỏ
    thay vì chặn (nhãn rác của client không được làm hỏng đăng
    nhập), và cắt về 100 sau chuẩn hóa thay vì lỗi (NFC có thể
    tách một ký tự thành hai, nhãn đúng trần schema vẫn vượt
    cột String(100) nếu ghi thẳng).
    """
    cleaned = " ".join(
        unicodedata.normalize("NFC", label or "").split()
    )
    cleaned = "".join(
        ch for ch in cleaned if ord(ch) >= 32 and ord(ch) != 127
    )
    return cleaned[:100] or None


def _derive_username_base(email: str) -> str:
    """Username suy từ email cho caller nội bộ/cũ không truyền
    username (API đăng ký bắt buộc truyền) — cùng luật backfill
    V14: hạ chữ thường, ký tự lạ thành '_', bỏ chấm/gạch đầu-cuối,
    ngắn hơn 3 thì thêm hậu tố, cắt 30."""
    local = email.split("@", 1)[0].lower()
    base = _USERNAME_INVALID.sub("_", local).strip("._")
    if len(base) < 3:
        base = (base + "_user").strip("._") if base else "user"
    return base[:30].strip("._") or "user"


# Tên constraint/index unique thật ở DB (models/users.py + V14):
# email unique=True -> Postgres đặt tên users_email_key; username
# là unique index lower(username) tên uq_users_username_lower.
_EMAIL_UNIQUE_CONSTRAINT = "users_email_key"
_USERNAME_UNIQUE_CONSTRAINT = "uq_users_username_lower"


def _integrity_constraint_name(exc: IntegrityError) -> str | None:
    """Tên constraint gây IntegrityError, không soi substring bừa.

    asyncpg gắn ``constraint_name`` lên lỗi gốc, psycopg qua
    ``diag.constraint_name``; driver khác/không có thì chỉ nhận
    diện đúng hai tên constraint đã biết trong thông điệp (câu
    INSERT luôn chứa cả cột email lẫn username nên substring
    "username" không phân loại được — bug race 16/12/2026).
    """
    orig = getattr(exc, "orig", None)
    name = getattr(orig, "constraint_name", None)
    if not name:
        name = getattr(getattr(orig, "diag", None),
                       "constraint_name", None)
    if name:
        return str(name)
    message = str(exc)
    for known in (_EMAIL_UNIQUE_CONSTRAINT,
                  _USERNAME_UNIQUE_CONSTRAINT):
        if known in message:
            return known
    return None


def _require_strong_secret(secret_key: str) -> None:
    """Cap token moi bat buoc secret >= 32 ky tu (A115).

    Kiem tra luc cap, khong luc giai ma: token gia phai tra 401 ke ca
    khi cau hinh secret ngan, khong duoc thanh 500.
    """
    if not secret_key or len(secret_key) < 32:
        raise ValueError(
            "secret_key phai dai it nhat 32 ky tu "
            "(doc tu bien moi truong, khong commit)."
        )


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
    _require_strong_secret(secret_key)
    now = _now(issued_at)
    payload = {
        "sub": str(user_id),
        "roles": [role],
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid4()),
    }
    return jwt.encode(payload, secret_key, algorithm="HS256")


def _decode_jwt(token: str, secret_key: str) -> dict:
    try:
        return jwt.decode(token, secret_key, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise AuthenticationError(
            "Link/token đã hết hạn.", reason="expired_token"
        ) from None
    except jwt.InvalidTokenError:
        raise AuthenticationError(
            "Link/token không hợp lệ.", reason="invalid_token"
        ) from None


def create_email_verification_token(
    *,
    user_id: UUID,
    secret_key: str,
    expires_at: datetime,
    issued_at: datetime | None = None,
) -> str:
    """Link xác minh email — JWT stateless, purpose=email_verify (§7.2).

    Có jti để hai link gửi trong cùng 1 giây không trùng nhau. Không
    lưu DB: hết hạn thì gửi lại link mới (resend_verification).
    """
    _require_strong_secret(secret_key)
    now = _now(issued_at)
    payload = {
        "sub": str(user_id),
        "purpose": "email_verify",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid4()),
    }
    return jwt.encode(payload, secret_key, algorithm="HS256")


# -- Mailer ---------------------------------------------------------------


class Mailer(Protocol):
    """Gửi email xác minh / đặt lại mật khẩu / nhắc tài khoản đã tồn tại.
    Bản thật: SmtpMailer (Gmail SMTP)."""

    async def send_verification(self, *, email: str, token: str) -> None:
        """Gửi link xác minh email (token trong link, hạn 24 giờ)."""
        ...

    async def send_password_reset(self, *, email: str, token: str) -> None:
        """Gửi link đặt lại mật khẩu (token trong link, hạn 1 giờ)."""
        ...

    async def send_account_exists_notice(self, *, email: str) -> None:
        """Nhắc email này đã có tài khoản — cảnh báo chủ email có
        người đang thử đăng ký bằng email của họ. Vẫn gửi trên
        đường trùng (quyết của anh 2026-12-10: vừa gửi email nhắc
        vừa trả lỗi 422 rõ), không chứa link/token gì."""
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
    được link); mailer SMTP thật PHẢI gửi mà không log link/token
    (Đ14 cấm log token/secret/mật khẩu).
    """

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:8000",
        frontend_base_url: str = "http://localhost:3000",
    ) -> None:
        # base_url: gốc API — link xác minh tro về GET /auth/verify-email.
        # frontend_base_url: gốc trang web — link reset tro về
        # /reset-password (trang frontend).
        self.base_url = base_url.rstrip("/")
        self.frontend_base_url = frontend_base_url.rstrip("/")
        self.sent: list[SentMail] = []
        self._log = logging.getLogger("marubatsu.auth.dev_mailer")

    async def send_verification(self, *, email: str, token: str) -> None:
        url = f"{self.base_url}/auth/verify-email?token={token}"
        self._log.info("DEV mailer — verification link for %s: %s", email, url)
        self.sent.append(SentMail("verification", email, token, url))

    async def send_password_reset(self, *, email: str, token: str) -> None:
        url = f"{self.frontend_base_url}/reset-password?token={token}"
        self._log.info("DEV mailer — password reset link for %s: %s", email, url)
        self.sent.append(
            SentMail("password_reset", email, token, url)
        )

    async def send_account_exists_notice(self, *, email: str) -> None:
        self._log.info(
            "DEV mailer — account-exists notice for %s", email
        )
        self.sent.append(SentMail("account_exists", email, None, None))


class SmtpMailer:
    """Mailer thật — Gmail SMTP (STARTTLS, cổng 587).

    KHÔNG log link/token bao giờ (Đ14): log chỉ ghi đã gửi cho email
    nào. smtplib chặn (blocking) nên gửi trong ``asyncio.to_thread``.
    Lỗi gửi (sai mật khẩu ứng dụng, mất mạng, ...) → ServiceError để
    router trả thông báo tiếng Việt, không lộ chi tiết SMTP.
    """

    def __init__(
        self,
        *,
        host: str,
        port: int = 587,
        user: str,
        password: str,
        base_url: str = "http://localhost:8000",
        frontend_base_url: str = "http://localhost:3000",
    ) -> None:
        self._host = host
        self._port = port
        self._user = user
        self._password = password
        self.base_url = base_url.rstrip("/")
        self.frontend_base_url = frontend_base_url.rstrip("/")
        self._log = logging.getLogger("marubatsu.auth.smtp_mailer")

    def _send_blocking(self, *, to_email: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self._user
        msg["To"] = to_email
        msg.set_content(body)
        try:
            with smtplib.SMTP(self._host, self._port, timeout=15) as smtp:
                smtp.starttls()
                smtp.login(self._user, self._password)
                smtp.send_message(msg)
        except (smtplib.SMTPException, OSError) as exc:
            # Không log token/link — body KHÔNG được đưa vào log.
            self._log.warning(
                "SMTP send failed to %s: %s", to_email, type(exc).__name__
            )
            raise ServiceError(
                "Không gửi được email — thử lại sau."
            ) from exc

    async def _send(
        self, *, to_email: str, subject: str, body: str
    ) -> None:
        # Email nền P1: không chặn request đăng ký/quên mật khẩu,
        # gửi ở task nền timeout 20 giây, lỗi chỉ log.
        async def _background() -> None:
            try:
                await asyncio.wait_for(
                    asyncio.to_thread(
                        self._send_blocking,
                        to_email=to_email,
                        subject=subject,
                        body=body,
                    ),
                    timeout=20,
                )
                self._log.info(
                    "SMTP mail sent to %s: %s", to_email, subject
                )
            except Exception as exc:
                self._log.warning(
                    "SMTP background failed to %s: %s",
                    to_email,
                    type(exc).__name__,
                )

        asyncio.create_task(_background())

    async def send_verification(self, *, email: str, token: str) -> None:
        url = f"{self.base_url}/auth/verify-email?token={token}"
        body = (
            "Chào bạn,\n\n"
            "Bấm link sau để xác minh email tài khoản Marubatsu của bạn:\n"
            f"{url}\n\n"
            f"Link có hiệu lực {EMAIL_VERIFY_EXPIRE_HOURS} giờ. "
            "Nếu bạn không đăng ký tài khoản này thì bỏ qua email này.\n"
        )
        await self._send(
            to_email=email,
            subject="Xác minh email — Marubatsu",
            body=body,
        )

    async def send_password_reset(self, *, email: str, token: str) -> None:
        url = f"{self.frontend_base_url}/reset-password?token={token}"
        body = (
            "Chào bạn,\n\n"
            "Bấm link sau để đặt lại mật khẩu tài khoản Marubatsu của bạn:\n"
            f"{url}\n\n"
            f"Link có hiệu lực {PASSWORD_RESET_EXPIRE_HOURS} giờ. "
            "Nếu bạn không yêu cầu đặt lại mật khẩu thì bỏ qua email này.\n"
        )
        await self._send(
            to_email=email,
            subject="Đặt lại mật khẩu — Marubatsu",
            body=body,
        )

    async def send_account_exists_notice(self, *, email: str) -> None:
        body = (
            "Chào bạn,\n\n"
            "Email này đã có tài khoản Marubatsu. Nếu bạn quên mật khẩu "
            "thì dùng chức năng quên mật khẩu để đặt lại.\n"
        )
        await self._send(
            to_email=email,
            subject="Tài khoản Marubatsu đã tồn tại",
            body=body,
        )


# -- Đếm lần đăng nhập sai (Đ14) ------------------------------------------


@dataclass
class _AttemptEntry:
    count: int = 0
    locked_until: datetime | None = None
    last_at: datetime | None = None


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
        self._guards: dict[str, asyncio.Lock] = {}

    @asynccontextmanager
    async def guard(self, email: str):
        """Tuần tự hóa kiểm-khóa + kiểm mật khẩu + ghi lần sai theo
        định danh. Không có khóa này, một loạt lượt song song cùng
        định danh đều qua ``is_locked`` trước khi lần sai nào được
        ghi (bcrypt ``await`` xếp hàng) nên dò được nhiều hơn
        ``max_failures`` mật khẩu trong một loạt, né khóa tạm.
        Tracker là singleton dùng chung mọi request (deps) nên khóa
        ở đây bao được cả các service instance khác nhau; định danh
        khác nhau không chặn nhau. Dọn khóa khi hết người chờ để
        dict không phình theo định danh rác."""
        lock = self._guards.get(email)
        if lock is None:
            lock = asyncio.Lock()
            self._guards[email] = lock
        await lock.acquire()
        try:
            yield
        finally:
            lock.release()
            waiters = getattr(lock, "_waiters", None)
            if not lock.locked() and not waiters:
                if self._guards.get(email) is lock:
                    del self._guards[email]

    def _expire(self, email: str, now: datetime) -> _AttemptEntry | None:
        """Hết khóa thì reset bộ đếm (audit đợt 2: trước đây count
        giữ nguyên >=5 nên sai 1 lần sau khi hết khóa là khóa lại
        ngay, khóa vĩnh viễn tới khi đăng nhập đúng)."""
        entry = self._entries.get(email)
        if entry is None:
            return None
        if entry.locked_until is not None and now >= entry.locked_until:
            del self._entries[email]
            return None
        return entry

    def is_locked(self, email: str, now: datetime) -> bool:
        entry = self._expire(email, now)
        return (
            entry is not None
            and entry.locked_until is not None
            and now < entry.locked_until
        )

    def record_failure(self, email: str, now: datetime) -> None:
        # Dọn bộ nhớ: định danh rác (spam enumeration) không phình
        # dict vô hạn — mục cũ hơn cửa sổ khóa và không đang khóa
        # thì bỏ khi dict lớn.
        if len(self._entries) > 1000:
            stale = [
                key
                for key, e in self._entries.items()
                if e.last_at is not None
                and now - e.last_at > self._lock
                and not (e.locked_until and now < e.locked_until)
            ]
            for key in stale:
                del self._entries[key]
        entry = self._expire(email, now)
        if entry is None:
            entry = _AttemptEntry()
            self._entries[email] = entry
        entry.count += 1
        entry.last_at = now
        if entry.count >= self._max_failures:
            entry.locked_until = now + self._lock

    def record_success(self, email: str) -> None:
        self._entries.pop(email, None)

    def failures(self, email: str) -> int:
        """Số lần sai liên tiếp hiện tại (dùng cho test)."""
        entry = self._entries.get(email)
        return entry.count if entry is not None else 0


class PasswordResetCooldown:
    """Giới hạn gửi lại link quên mật khẩu: mỗi email 1 lần / 2 phút.

    Theo dõi thời gian gửi gần nhất của từng email (đã chuẩn hóa) trong
    bộ nhớ tiến trình — giống LoginAttemptTracker, không lưu DB (Part 2
    không có cột). Áp dụng cho MỌI email kể cả chưa có tài khoản để
    không lộ email nào tồn tại (§7.7): gửi sớm hơn 2 phút thì chặn
    giống nhau, không phân biệt email có hay chưa.
    """

    def __init__(
        self,
        *,
        cooldown_seconds: int = PASSWORD_RESET_RESEND_SECONDS,
    ) -> None:
        self._cooldown = timedelta(seconds=cooldown_seconds)
        self._last: dict[str, datetime] = {}

    def is_cooling_down(self, email: str, now: datetime) -> bool:
        last = self._last.get(email)
        return last is not None and now - last < self._cooldown

    def record(self, email: str, now: datetime) -> None:
        if len(self._last) > 1000:
            expired = [
                key
                for key, last in self._last.items()
                if now - last >= self._cooldown
            ]
            for key in expired:
                del self._last[key]
        self._last[email] = now

    def seconds_left(self, email: str, now: datetime) -> int:
        """Số giây còn phải đợi (0 nếu đã hết thời gian chờ). Dùng cho test."""
        last = self._last.get(email)
        if last is None:
            return 0
        left = self._cooldown - (now - last)
        return max(0, int(left.total_seconds()))


# -- Kiểu trả về -----------------------------------------------------------


@dataclass(frozen=True)
class RegisterResult:
    """Kết quả đăng ký thành công — email đã tồn tại thì service
    raise EmailTakenError "Email đã được sử dụng." (422, mã
    email_taken) thay vì giấu (quyết của anh 2026-12-10, đổi so
    với §7.2 cũ)."""

    user_id: UUID
    email: str


@dataclass(frozen=True)
class LoginResult:
    """Cặp token sau đăng nhập / refresh thành công."""

    user_id: UUID
    roles: list[str]
    access_token: str
    refresh_token: str
    access_expires_at: datetime
    refresh_expires_at: datetime
    # Hồ sơ user kèm token (TokenOut.user) — chính dòng user vừa
    # đọc ở login/refresh, không query thêm.
    user: User
    # Thời điểm đăng nhập để router ghi last_login_at ở nền sau
    # phản hồi (Chủ tịch quyết 11/12: giữ ghi, không chặn login).
    login_at: datetime | None = None
    current_course_id: UUID | None = None
    current_lesson_id: UUID | None = None


@dataclass(frozen=True)
class AccessClaims:
    """Claims giải mã từ access JWT."""

    user_id: UUID
    roles: list[str]
    issued_at: datetime
    expires_at: datetime


def decode_access_token_claims(*, token: str, secret_key: str) -> AccessClaims:
    """Giải mã + kiểm tra access JWT không cần dựng AuthService.

    Đường xác thực mỗi request chỉ cần chữ ký/hạn/claims; dựng cả
    DefaultAuthService (kèm kiểm tra độ dài secret_key) khiến token
    giả nhận 500 thay vì 401 khi cấu hình secret ngắn (A115). Secret
    yếu ở production bị chặn lúc khởi động trong app.config.
    """
    claims = _decode_jwt(token, secret_key)
    try:
        user_id = UUID(str(claims["sub"]))
        roles = list(claims["roles"])
        issued_at = datetime.fromtimestamp(claims["iat"], tz=timezone.utc)
        expires_at = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)
    except (KeyError, ValueError, AttributeError, TypeError):
        raise AuthenticationError("Access token không hợp lệ.") from None
    return AccessClaims(
        user_id=user_id,
        roles=roles,
        issued_at=issued_at,
        expires_at=expires_at,
    )


# -- Protocol ---------------------------------------------------------------


class AuthService(Protocol):
    """Đăng ký, đăng nhập, JWT, refresh, đăng xuất,
    quên mật khẩu, quản trị user — Phần 3 §7."""

    async def register(
        self,
        *,
        email: str,
        password: str,
        name: str | None = None,
        username: str | None = None,
        consent: bool = False,
        policy_version: str | None = None,
        now: datetime | None = None,
    ) -> RegisterResult:
        """Đăng ký tài khoản mới (role 'user', chưa xác minh) — gửi
        email xác minh (Đ6 đảo lại 2026-12-10). Bắt buộc có cờ đồng
        ý (audit pháp lý): thiếu hoặc False thì từ chối; đồng ý thì
        lưu bằng chứng (ai, thời điểm, mục đích, phiên bản chính
        sách) vào bảng user_consents cùng transaction với tạo user.
        Email đã tồn tại → EmailTakenError "Email đã được sử dụng."
        (422, mã email_taken) — vừa gửi email nhắc cho chủ email vừa
        trả lỗi rõ."""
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
        """Đăng nhập — CHẶN khi chưa xác minh email (Đ6 đảo lại +
        anh chốt 2026-12-10 16:53: xác minh CHỈ CHẶN ĐĂNG NHẬP);
        Đ14 khóa 15 phút sau 5 lần sai liên tiếp."""
        ...

    async def record_last_login(
        self, *, user_id: UUID, at: datetime
    ) -> None:
        """Ghi last_login_at ở nền sau khi login đã phản hồi."""
        ...

    async def refresh(
        self,
        *,
        refresh_token: str,
        now: datetime | None = None,
    ) -> LoginResult:
        """Xoay refresh token — cấp cặp token mới; mã cũ còn xoay
        tiếp được trong 5 phút grace period (anh chốt 10/12 16:49);
        hạn mới = lúc refresh + 7 ngày (trượt, Đ7)."""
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
        now: datetime | None = None,
    ) -> None:
        """Đổi mật khẩu (đã đăng nhập) — xong thu hồi toàn bộ refresh
        token."""
        ...

    async def change_username(
        self, *, user_id: UUID, username: str
    ) -> User:
        """Đổi username duy nhất, regex chữ thường, chặn dưới 1 ngày."""
        ...

    async def change_display_name(
        self, *, user_id: UUID, name: str | None
    ) -> User:
        """Đổi tên hiển thị: không duy nhất, không cooldown,
        tối đa 100 ký tự, rỗng = xóa về NULL."""
        ...

    async def set_tour_seen(
        self, *, user_id: UUID, tour_seen: bool
    ) -> User:
        ...

    async def delete_own_account(
        self, *, user_id: UUID, password: str, avatar_cleanup=None
    ) -> None:
        """User tự xóa cứng tài khoản của chính mình (audit pháp lý,
        mục 2): kiểm tra mật khẩu hiện tại, chặn admin cuối cùng,
        xóa hết dữ liệu riêng (tiến độ, trạng thái học, từ tự tạo,
        refresh token, bằng chứng đồng ý) rồi xóa cứng dòng user
        trong 1 transaction. Tài khoản bị khóa → 401 như chưa đăng
        nhập (quyết (b) 11/12: ``get_current_user`` không trả về user
        bị khóa nên router không bao giờ đưa user bị khóa tới đây;
        service kiểm tra ``is_activated`` để cùng hành vi khi gọi
        trực tiếp)."""
        ...

    async def create_user_by_admin(
        self,
        *,
        admin_id: UUID,
        email: str,
        password: str,
        name: str | None = None,
        username: str | None = None,
        role: str = "user",
        now: datetime | None = None,
    ) -> User:
        """Admin tạo tài khoản (Đ15). Khác đăng ký công khai: email trùng
        thì báo lỗi rõ (admin đã thấy danh sách user nên không cần giấu
        như §7.2); admin đánh dấu xác minh ngay (hướng (a), anh duyệt
        11/12) nên không gửi mail xác minh — tài khoản đăng nhập được
        luôn."""
        ...

    async def delete_user_by_admin(
        self, *, admin_id: UUID, user_id: UUID
    ) -> User:
        """Admin xóa mềm tài khoản (Đ15, Phần 2 §3.7): users.is_deleted
        = True + users.is_activated = False, từ tự tạo của user đó
        cũng is_deleted = True, thu hồi hết refresh token. Không tự
        xóa mình, không xóa admin cuối. Không có xóa vật lý ở đây."""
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
        custom_words: CustomWordRepository,
        progress: LearningProgressRepository,
        study_states: UserStudyStateRepository,
        refresh_tokens: RefreshTokenRepository,
        consents: UserConsentRepository,
        mailer: Mailer,
        secret_key: str,
        access_token_expire_minutes: int = 60,
        refresh_token_expire_days: int = REFRESH_TOKEN_EXPIRE_DAYS,
        attempts: LoginAttemptTracker | None = None,
        reset_cooldown: PasswordResetCooldown | None = None,
        resend_cooldown: PasswordResetCooldown | None = None,
        notice_cooldown: PasswordResetCooldown | None = None,
    ) -> None:
        # Khong chan khoi tao khi secret ngan (A115): giai ma token
        # gia phai tra 401, khong phai 500. Secret ngan bi chan luc
        # cap token (_require_strong_secret) va luc khoi dong
        # production (Settings validator).
        if access_token_expire_minutes <= 0:
            raise ValueError(
                "access_token_expire_minutes phải lớn hơn 0 "
                "(Đ7: 60 phút mặc định)."
            )
        super().__init__(session)
        self._users = users
        self._custom_words = custom_words
        self._progress = progress
        self._study_states = study_states
        self._refresh_tokens = refresh_tokens
        self._consents = consents
        self._mailer = mailer
        self._secret_key = secret_key
        self._access_token_expire_minutes = access_token_expire_minutes
        if refresh_token_expire_days <= 0:
            raise ValueError(
                "refresh_token_expire_days phải lớn hơn 0 "
                "(mặc định 7 ngày từ REFRESH_TOKEN_EXPIRE_DAYS)."
            )
        self._refresh_token_expire_days = refresh_token_expire_days
        self._attempts = attempts or LoginAttemptTracker()
        self._reset_cooldown = reset_cooldown or PasswordResetCooldown()
        # Audit đợt 2: cooldown mail theo email riêng từng loại để
        # resend/notice không chặn lẫn forgot-password.
        self._resend_cooldown = resend_cooldown or PasswordResetCooldown(
            cooldown_seconds=EMAIL_MAIL_COOLDOWN_SECONDS
        )
        self._notice_cooldown = notice_cooldown or PasswordResetCooldown(
            cooldown_seconds=EMAIL_MAIL_COOLDOWN_SECONDS
        )
        # Mốc xoay refresh theo dòng: row_id -> [thời điểm].
        self._refresh_rotations: dict[UUID, list[datetime]] = {}

    # -- Đăng ký ------------------------------------------------------------

    async def _resolve_username(
        self, username: str | None, email: str
    ) -> str:
        """Username truyền vào: kiểm trùng không phân biệt hoa
        thường (kể cả tài khoản đã xóa mềm/tắt — UNIQUE ở DB tính
        mọi dòng). Không truyền (caller nội bộ/cũ; API bắt buộc):
        suy từ email, trùng thì thêm hậu tố _2/_3 như backfill V14."""
        if username is not None:
            existing = await self._users.get_by_username(
                username,
                include_deleted=True,
                include_inactive=True,
            )
            if existing is not None:
                raise UsernameTakenError(
                    "Tên đăng nhập này đã được sử dụng."
                )
            return username
        base = _derive_username_base(email)
        candidate = base
        suffix = 2
        while (
            await self._users.get_by_username(
                candidate,
                include_deleted=True,
                include_inactive=True,
            )
            is not None
        ):
            tail = f"_{suffix}"
            candidate = base[: 30 - len(tail)].rstrip("._") + tail
            suffix += 1
        return candidate


    async def _raise_user_insert_conflict(
        self,
        exc: IntegrityError,
        *,
        email: str,
        username: str,
        email_error: Exception,
    ) -> None:
        """Đổi IntegrityError thua race insert user thành lỗi trùng rõ.

        Dùng chung cho đăng ký công khai và Admin tạo tài khoản
        (tồn dư #943: đường Admin chưa bọc nên race thành 500).
        Phân loại theo tên constraint thật, ưu tiên email trước
        username như đường kiểm trước (bug 16/12/2026: race cùng
        email, username suy từ email cũng trùng, DB báo constraint
        username trước mà soi substring "username" nên trả sai
        UsernameTakenError). ``email_error`` là lỗi trùng email của
        từng đường (đăng ký: EmailTakenError; Admin:
        ValidationError như kiểm trước). Luôn ném lỗi, không return.
        """
        constraint = _integrity_constraint_name(exc)
        if constraint == _EMAIL_UNIQUE_CONSTRAINT:
            raise email_error from None
        defer = bool(
            getattr(self._session, "info", {}).get(
                "manager_defer_commit"
            )
        )
        if constraint == _USERNAME_UNIQUE_CONSTRAINT:
            # Cả email lẫn username cùng trùng thì DB chỉ báo một
            # constraint; tra lại email để ưu tiên lỗi email.
            # Transaction đã hỏng sau IntegrityError nên rollback
            # trước khi tra (người thắng race đã commit mới gây
            # được lỗi unique này). Trong savepoint của caller
            # (manager_defer_commit) thì không rollback toàn cục,
            # giữ lỗi username.
            if not defer:
                await self._rollback()
                winner = await self._users.get_by_email(
                    email,
                    include_deleted=True,
                    include_inactive=True,
                )
                if winner is not None:
                    raise email_error from None
            raise UsernameTakenError(
                "Tên đăng nhập này đã được sử dụng."
            ) from None
        # Constraint lạ: tra lại theo thứ tự email -> username sau
        # rollback; không trùng cái nào thì ném lại lỗi gốc, không
        # đoán mã lỗi.
        if not defer:
            await self._rollback()
            if await self._users.get_by_email(
                email,
                include_deleted=True,
                include_inactive=True,
            ) is not None:
                raise email_error from None
            if await self._users.get_by_username(
                username,
                include_deleted=True,
                include_inactive=True,
            ) is not None:
                raise UsernameTakenError(
                    "Tên đăng nhập này đã được sử dụng."
                ) from None
        raise exc

    @atomic
    async def register(
        self,
        *,
        email: str,
        password: str,
        name: str | None = None,
        username: str | None = None,
        consent: bool = False,
        policy_version: str | None = None,
        now: datetime | None = None,
    ) -> RegisterResult:
        ts = _now(now)
        email = _normalize_email(email)
        _validate_email(email)
        _validate_password(password)
        # Username kiểm định dạng ở bước validate (trước cờ đồng ý
        # và kiểm trùng — thứ tự cố định review Bảo mật); tên hiển
        # thị không bắt buộc nữa (V14 name NULL).
        if username is not None:
            username = _validate_username(username)
        name = _clean_display_name(name)
        # Audit pháp lý (lỗi đỏ): đăng ký bắt buộc có cờ đồng ý —
        # kiểm tra TRƯỚC khi tra email đã tồn tại để không tiết lộ
        # email nào đã có tài khoản qua mã lỗi (§7.2).
        if consent is not True:
            raise ValidationError(
                "Bạn phải đồng ý Điều khoản sử dụng và Chính sách "
                "bảo mật để đăng ký."
            )
        existing = await self._users.get_by_email(
            email, include_deleted=True, include_inactive=True
        )
        if existing is not None:
            # Anh chốt 2026-12-10: hiện rõ lỗi trùng email để
            # frontend hiện "Email đã được sử dụng." — đổi so với
            # §7.2 cũ (giấu bằng 201 giả thành công). Email nhắc
            # vẫn gửi cho chủ email (cảnh báo có người đang thử
            # đăng ký bằng email của họ — theo review Bảo mật),
            # rồi mới raise lỗi 422 (mã email_taken).
            # Chỉ đổi riêng POST /auth/register; login,
            # resend-verification và forgot-password vẫn giấu
            # email như cũ (đăng ký là endpoint duy nhất tiết lộ).
            # Thứ tự kiểm tra (cố định — review Bảo mật): validate
            # định dạng / mật khẩu / tên → cờ đồng ý (nhánh
            # legal-consent-delete, phải đứng TRƯỚC bước này sau
            # khi merge) → kiểm tra email trùng → kiểm tra username
            # trùng (khi làm phần username) → tạo user. Nhánh này
            # KHÔNG merge vào dev trước nhánh legal-consent-delete
            # — sau khi nhánh đó merge thì rebase và kiểm tra lại
            # thứ tự trong code thật.
            # Audit đợt 2: mail nhắc cũng cooldown 2 phút/email —
            # đổi IP spam đăng ký trùng không mail bomb chủ email;
            # lỗi trùng vẫn trả như cũ (quyết định 10/12).
            if not self._notice_cooldown.is_cooling_down(email, ts):
                self._notice_cooldown.record(email, ts)
                await self._mailer.send_account_exists_notice(email=email)
            raise EmailTakenError("Email đã được sử dụng.")
        username = await self._resolve_username(username, email)
        user = User(
            email=email,
            username=username,
            password_hash=await _hash_password_async(password),
            name=name,
            role="user",
            # Chưa xác minh — bấm link trong email thì verify_email
            # đặt email_verified_at (Đ6 đảo lại 2026-12-10).
            email_verified_at=None,
            is_deleted=False,
            is_activated=True,
            # Mặc định tường minh: không dựa vào default cột DB
            # (object chưa flush/refresh sẽ giữ None, vỡ UserOut).
            tour_seen=False,
        )
        try:
            await self._users.add(user)
        except IntegrityError as exc:
            # Chốt chặn thật ở DB (review Bảo mật): kiểm tra trước
            # rồi insert thì 2 lần đăng ký cùng lúc vẫn lọt cả hai
            # kiểm trước — unique ở DB chặn lần insert thua race
            # bằng IntegrityError ở flush trong add(); đổi thành
            # lỗi trùng rõ thay vì để thành 500.
            await self._raise_user_insert_conflict(
                exc,
                email=email,
                username=username,
                email_error=EmailTakenError(
                    "Email đã được sử dụng."
                ),
            )
        # Bằng chứng đồng ý — cùng transaction với tạo user (@atomic:
        # tạo user thất bại thì rollback luôn dòng này, không để lại
        # bằng chứng mồ côi). Phiên bản: client gửi kèm bản nó đã
        # hiển thị; không gửi (hoặc rỗng) thì dùng bản hiện tại.
        version = (policy_version or "").strip() or CURRENT_POLICY_VERSION
        await self._consents.add(
            UserConsent(
                user_id=user.id,
                purpose=CONSENT_PURPOSE_REGISTER,
                policy_version=version,
                consented_at=ts,
            )
        )
        token = create_email_verification_token(
            user_id=user.id,
            secret_key=self._secret_key,
            expires_at=ts + timedelta(hours=EMAIL_VERIFY_EXPIRE_HOURS),
            issued_at=ts,
        )
        await self._mailer.send_verification(email=email, token=token)
        return RegisterResult(user_id=user.id, email=email)

    @atomic
    async def verify_email(
        self, *, token: str, now: datetime | None = None
    ) -> User:
        """Bấm link xác minh → đặt email_verified_at = now."""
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
        """Gửi lại link xác minh (email chưa tồn tại / đã xác minh thì
        im lặng, không tiết lộ)."""
        ts = _now(now)
        normalized = _normalize_email(email)
        # Audit đợt 2: cooldown 2 phút/email như forgot-password,
        # kiểm trước khi tra user + ghi cho mọi email để không lộ
        # tồn tại; giới hạn IP 3/15 phút bị né bằng đổi IP.
        if self._resend_cooldown.is_cooling_down(normalized, ts):
            raise ValidationError(
                "Vui lòng đợi 2 phút trước khi gửi lại link."
            )
        self._resend_cooldown.record(normalized, ts)
        user = await self._users.get_by_email(
            normalized, include_inactive=True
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

    async def login(
        self,
        *,
        email: str,
        password: str,
        device_label: str | None = None,
        now: datetime | None = None,
    ) -> LoginResult:
        # Guard theo định danh đã chuẩn hóa: loạt song song cùng
        # định danh tuần tự như đường thường, lượt thứ 6 thấy khóa
        # thay vì cùng qua is_locked trước khi lần sai được ghi.
        async with self._attempts.guard(_normalize_email(email)):
            return await self._login_once(
                email=email,
                password=password,
                device_label=device_label,
                now=now,
            )

    @atomic
    async def _login_once(
        self,
        *,
        email: str,
        password: str,
        device_label: str | None = None,
        now: datetime | None = None,
    ) -> LoginResult:
        ts = _now(now)
        # Khoa dem lan dang nhap sai dung cung dang chuan hoa NFC
        # nhu email, neu khong luan phien NFD/NFC tach hai khoa dem
        # va ne duoc khoa tam. Username ASCII khong doi.
        identifier = _normalize_email(email)
        email = identifier
        if self._attempts.is_locked(identifier, ts):
            raise AccountLockedError(
                "Đăng nhập bị khóa tạm thời sau nhiều lần sai — "
                "thử lại sau 15 phút."
            )
        if "@" in identifier:
            user = await self._users.get_by_email(
                email, include_inactive=True
            )
        else:
            user = await self._users.get_by_username(
                identifier, include_inactive=True
            )
        if user is None:
            # Không tiết lộ "email chưa tồn tại" (§7.3) cả qua
            # timing: vẫn checkpw với hash giả cost 11 như email
            # thật rồi mới báo sai chung chung.
            await _check_password_async(password, _DUMMY_PASSWORD_HASH)
            self._attempts.record_failure(identifier, ts)
            raise AuthenticationError(
                "Tên đăng nhập, email hoặc mật khẩu không đúng.",
                reason="bad_credentials",
            )
        if user.is_activated is False:
            raise AccountLockedError(
                "Tài khoản đã bị khóa — liên hệ quản trị viên."
            )
        if not await _check_password_async(password, user.password_hash):
            self._attempts.record_failure(identifier, ts)
            raise AuthenticationError(
                "Tên đăng nhập, email hoặc mật khẩu không đúng.",
                reason="bad_credentials",
            )
        # Cổng xác minh email (Đ6 đảo lại + anh chốt 2026-12-10 16:53):
        # xác minh CHỈ CHẶN ĐĂNG NHẬP — học/tra cứu (endpoint công
        # khai) không bị chặn. Kiểm tra SAU khi mật khẩu đúng để
        # không lộ trạng thái xác minh khi chưa biết mật khẩu; lần
        # chặn này không tính là đăng nhập sai (mật khẩu đã đúng).
        if user.email_verified_at is None:
            raise AuthenticationError(
                "Email chưa xác minh — kiểm tra hộp thư để bấm link "
                "xác minh (link có hiệu lực 24 giờ). Gửi lại link qua "
                "chức năng gửi lại email xác minh.",
                reason="email_unverified",
            )
        # Race khóa tài khoản/hạ vai/đổi mật khẩu: bản chụp trên
        # đọc không khóa, Admin khóa + thu hồi refresh (hoặc hạ
        # vai, đặt lại mật khẩu) song song có thể đã commit trong
        # lúc kiểm bcrypt. Khóa dòng user rồi kiểm lại trước khi
        # cấp token: lượt khóa trước thì login bị chặn/cấp đúng
        # vai mới; lượt khóa sau phải chờ login commit rồi thu
        # hồi cả refresh token vừa cấp như đường tuần tự.
        locked = await self._users.get_by_id(
            user.id, include_inactive=True, for_update=True
        )
        if locked is None:
            raise AuthenticationError(
                "Tên đăng nhập, email hoặc mật khẩu không đúng.",
                reason="bad_credentials",
            )
        if locked.is_activated is False:
            raise AccountLockedError(
                "Tài khoản đã bị khóa — liên hệ quản trị viên."
            )
        if locked.email_verified_at is None:
            raise AuthenticationError(
                "Email chưa xác minh — kiểm tra hộp thư để bấm link "
                "xác minh (link có hiệu lực 24 giờ). Gửi lại link qua "
                "chức năng gửi lại email xác minh.",
                reason="email_unverified",
            )
        if locked.password_hash != user.password_hash and not (
            await _check_password_async(password, locked.password_hash)
        ):
            self._attempts.record_failure(identifier, ts)
            raise AuthenticationError(
                "Tên đăng nhập, email hoặc mật khẩu không đúng.",
                reason="bad_credentials",
            )
        user = locked
        self._attempts.record_success(identifier)
        # Không rehash xuống: hash cũ cost 12 giữ nguyên, chỉ
        # mật khẩu mới dùng cost cấu hình (Giám đốc chốt 11/12).
        # last_login_at ghi ở nền sau phản hồi (router BackgroundTasks
        # gọi record_last_login) — bớt 1 UPDATE + vòng DB khỏi login.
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
            minutes=self._access_token_expire_minutes
        )
        refresh_expires_at = now + timedelta(
            days=self._refresh_token_expire_days
        )
        await self._refresh_tokens.add(
            RefreshToken(
                user_id=user.id,
                token_hash=_sha256_hex(raw_refresh),
                device_label=_clean_device_label(device_label),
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
        state = await self._study_states.get_by_user_scope(
            user.id, "study"
        )
        return LoginResult(
            user_id=user.id,
            roles=[user.role],
            current_course_id=(
                state.current_course_id if state is not None else None
            ),
            current_lesson_id=(
                state.current_lesson_id if state is not None else None
            ),
            access_token=access_token,
            refresh_token=raw_refresh,
            access_expires_at=access_expires_at,
            refresh_expires_at=refresh_expires_at,
            user=user,
            login_at=now,
        )

    @atomic
    async def record_last_login(
        self, *, user_id: UUID, at: datetime
    ) -> None:
        user = await self._users.get_by_id(
            user_id, include_inactive=True
        )
        if user is None:
            return
        if user.last_login_at is None or user.last_login_at < at:
            user.last_login_at = at
            await self._users.update(user)

    @atomic
    async def refresh(
        self,
        *,
        refresh_token: str,
        now: datetime | None = None,
    ) -> LoginResult:
        """Xoay refresh token — cấp cặp token mới; mã cũ còn xoay
        tiếp được trong 5 phút grace period (anh chốt 10/12 16:49);
        hạn mới = lúc refresh + 7 ngày (trượt, Đ7)."""
        ts = _now(now)
        # JOIN refresh + user 1 query (Giám đốc Backend duyệt 11/12:
        # bớt 1 vòng DB xa mỗi refresh).
        found = (
            await self._refresh_tokens.get_by_token_hash_with_user(
                _sha256_hex(refresh_token)
            )
        )
        row, user = found if found is not None else (None, None)
        used_previous = False
        if row is not None:
            logger.info("refresh_ok generation=current")
        if row is None:
            # Grace period (anh chốt 10/12 16:49, 60 giây): mã cũ
            # vừa bị thay thế vẫn xoay tiếp được trong 5 phút — 2
            # tab refresh cùng lúc không đá nhau ra ngoài.
            found = await (
                self._refresh_tokens.get_by_previous_token_hash_with_user(
                    _sha256_hex(refresh_token)
                )
            )
            row, user = found if found is not None else (None, None)
            generation = 0
            grace_expires_at = None
            if row is not None:
                token_hash = _sha256_hex(refresh_token)
                for gen, hash_attr, exp_attr in (
                    (1, "previous_token_hash", "previous_token_expires_at"),
                    (2, "previous2_token_hash", "previous2_token_expires_at"),
                    (3, "previous3_token_hash", "previous3_token_expires_at"),
                ):
                    if getattr(row, hash_attr, None) == token_hash:
                        generation = gen
                        grace_expires_at = getattr(row, exp_attr, None)
                        break
            if (
                row is None
                or generation == 0
                or grace_expires_at is None
                or grace_expires_at <= ts
            ):
                logger.info(
                    "refresh_failed reason=invalid_or_grace_expired "
                    "generation=%s",
                    generation or "unknown",
                )
                raise AuthenticationError(
                "Refresh token không hợp lệ.",
                reason="refresh_token_invalid",
            )
            used_previous = True
            logger.info("refresh_ok generation=%s", generation)
        if row.expires_at is not None and row.expires_at <= ts:
            raise AuthenticationError(
                "Refresh token đã hết hạn.",
                reason="refresh_token_expired",
            )
        if user is None:
            raise AuthenticationError(
                    "Refresh token không hợp lệ.",
                    reason="refresh_token_invalid",
                )
        if user.is_activated is False:
            raise AccountLockedError(
                "Tài khoản đã bị khóa — liên hệ quản trị viên."
            )
        # Audit đợt 2: trần xoay theo dòng trong cửa sổ 15 phút —
        # token hợp lệ bị spam xoay ghi DB/audit liên tục; dùng
        # thật đa tab vẫn xa trần. Quá trần không xoay, token hiện
        # hành giữ nguyên để hết cửa sổ dùng tiếp.
        window_start = ts - timedelta(
            minutes=REFRESH_ROTATION_WINDOW_MINUTES
        )
        rotations = [
            at
            for at in self._refresh_rotations.get(row.id, [])
            if at > window_start
        ]
        if len(rotations) >= REFRESH_ROTATIONS_PER_WINDOW:
            self._refresh_rotations[row.id] = rotations
            raise RateLimitedError(
                "Phiên đăng nhập làm mới quá nhiều lần — "
                "thử lại sau ít phút."
            )
        rotations.append(ts)
        self._refresh_rotations[row.id] = rotations
        if len(self._refresh_rotations) > 1000:
            stale = [
                key
                for key, ats in self._refresh_rotations.items()
                if not ats or ats[-1] <= window_start
            ]
            for key in stale:
                del self._refresh_rotations[key]
        # Xoay: ghi đè hash + hạn của dòng máy đó (mã cũ giữ lại
        # 5 phút grace period, xem _rotate_refresh); đọc role mới
        # từ DB để đổi role có hiệu lực chậm nhất ở lần refresh
        # sau (Đ15).
        new_raw, new_expires_at = await self._rotate_refresh(
            row, now=ts, used_previous=used_previous
        )
        access_expires_at = ts + timedelta(
            minutes=self._access_token_expire_minutes
        )
        access_token = create_access_token(
            user_id=user.id,
            role=user.role,
            secret_key=self._secret_key,
            expires_at=access_expires_at,
            issued_at=ts,
        )
        state = await self._study_states.get_by_user_scope(
            user.id, "study"
        )
        return LoginResult(
            user_id=user.id,
            roles=[user.role],
            access_token=access_token,
            refresh_token=new_raw,
            access_expires_at=access_expires_at,
            refresh_expires_at=new_expires_at,
            user=user,
            current_course_id=(
                state.current_course_id if state is not None else None
            ),
            current_lesson_id=(
                state.current_lesson_id if state is not None else None
            ),
        )

    async def _rotate_refresh(
        self,
        row: RefreshToken,
        *,
        now: datetime,
        used_previous: bool = False,
    ) -> tuple[str, datetime]:
        """Sinh refresh token mới cho một dòng, trả về (token gốc,
        hạn mới)."""
        raw = secrets.token_hex(TOKEN_BYTES)
        # Grace period (anh chốt 10/12 16:49, 60 giây): giữ hash cũ
        # thêm 5 phút để request mang mã cũ trong khoảng đó vẫn
        # xoay tiếp được thay vì 401.
        # Giữ 3 thế hệ cũ trong ân hạn 5 phút: dịch thế hệ.
        row.previous3_token_hash = getattr(row, "previous2_token_hash", None)
        row.previous3_token_expires_at = getattr(row, "previous2_token_expires_at", None)
        row.previous2_token_hash = row.previous_token_hash
        row.previous2_token_expires_at = row.previous_token_expires_at
        row.previous_token_hash = row.token_hash
        row.previous_token_expires_at = now + timedelta(
            seconds=REFRESH_TOKEN_GRACE_SECONDS
        )
        row.token_hash = _sha256_hex(raw)
        row.expires_at = now + timedelta(days=self._refresh_token_expire_days)
        row.last_used_at = now
        await self._refresh_tokens.update(row)
        return raw, row.expires_at

    @atomic
    async def logout(self, *, refresh_token: str) -> None:
        row = await self._refresh_tokens.get_by_token_hash(
            _sha256_hex(refresh_token)
        )
        if row is not None:
            user_cache.invalidate(row.user_id)
            await self._refresh_tokens.hard_delete(row)
        return None

    @atomic
    async def logout_everywhere(self, *, user_id: UUID) -> int:
        from app.services.manager_security import (
            revoke_management_access,
        )
        # Khóa dòng user trước khi thu hồi: login song song giữ
        # khóa này lúc cấp refresh token, không khóa thì lượt xóa
        # theo user không thấy token vừa chèn chưa commit và token
        # sống sót qua đăng xuất mọi máy. Thứ tự khóa user ->
        # refresh khớp login/đổi mật khẩu/khóa tài khoản.
        await self._users.get_by_id(
            user_id, include_inactive=True, for_update=True
        )
        await revoke_management_access(
            self._session, user_id, reason="logout_everywhere"
        )
        return await self._refresh_tokens.delete_by_user(user_id)

    # -- Quên / đặt lại / đổi mật khẩu ----------------------------------------

    @atomic
    async def request_password_reset(
        self, *, email: str, now: datetime | None = None
    ) -> None:
        ts = _now(now)
        normalized = _normalize_email(email)
        # Chặn gửi lại sớm hơn 2 phút — kiểm tra TRƯỚC khi tra user để
        # email có hay chưa đều bị chặn giống nhau (không lộ email tồn
        # tại, §7.7). Ghi lại thời gian gửi ngay cả khi email chưa có
        # tài khoản.
        if self._reset_cooldown.is_cooling_down(normalized, ts):
            raise ValidationError(
                "Vui lòng đợi 2 phút trước khi gửi lại link."
            )
        self._reset_cooldown.record(normalized, ts)
        user = await self._users.get_by_email(
            normalized, include_inactive=True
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
        # Khóa dòng user: hai lượt dùng cùng link song song thì
        # lượt sau chờ người thắng commit (hash đã xóa) rồi bị từ
        # chối — link đặt lại chỉ dùng được một lần.
        user = await self._users.get_by_reset_token_hash(
            _sha256_hex(token), for_update=True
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
        user.password_hash = await _hash_password_async(new_password)
        user.reset_password_token_hash = None
        user.reset_password_token_expired_at = None
        await self._users.update(user)
        # §7.5: đặt lại mật khẩu xong thu hồi toàn bộ refresh token.
        await self._refresh_tokens.delete_by_user(user.id)
        from app.services.manager_security import (
            revoke_management_access,
        )
        await revoke_management_access(
            self._session, user.id, reason="password_changed"
        )
        return user

    async def change_password(
        self,
        *,
        user_id: UUID,
        current_password: str,
        new_password: str,
        now: datetime | None = None,
    ) -> None:
        # Guard theo user như login: kiểm khóa nằm ngoài khóa dòng
        # user nên loạt song song xếp hàng trên dòng vẫn né được
        # khóa 5 lần nếu không tuần tự hóa từ kiểm-khóa.
        async with self._attempts.guard(f"change-password:{user_id}"):
            return await self._change_password_once(
                user_id=user_id,
                current_password=current_password,
                new_password=new_password,
                now=now,
            )

    @atomic
    async def _change_password_once(
        self,
        *,
        user_id: UUID,
        current_password: str,
        new_password: str,
        now: datetime | None = None,
    ) -> None:
        ts = _now(now)
        # Audit đợt 2: brute mật khẩu hiện tại khóa theo user
        # (5 sai/15 phút như đăng nhập) — access token bị lộ
        # không dò được mật khẩu qua đường đổi mật khẩu, đổi IP
        # không né được.
        attempt_key = f"change-password:{user_id}"
        if self._attempts.is_locked(attempt_key, ts):
            raise AccountLockedError(
                "Đổi mật khẩu bị khóa tạm thời sau nhiều lần sai — "
                "thử lại sau 15 phút."
            )
        # Khóa dòng user trước khi kiểm mật khẩu hiện tại: hai lượt
        # đổi song song cùng biết mật khẩu cũ (chính chủ đá kẻ lộ
        # mật khẩu, kẻ đó chạy đua) thì lượt sau chờ người thắng
        # commit rồi kiểm trên hash mới — mật khẩu cũ không còn
        # khớp nên bị từ chối như đường tuần tự, không ghi đè mật
        # khẩu người thắng/thu hồi phiên lần hai.
        user = await self._users.get_by_id(user_id, for_update=True)
        if user is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if not await _check_password_async(
            current_password, user.password_hash
        ):
            self._attempts.record_failure(attempt_key, ts)
            raise AuthenticationError("Mật khẩu hiện tại không đúng.")
        self._attempts.record_success(attempt_key)
        _validate_password(new_password)
        user.password_hash = await _hash_password_async(new_password)
        await self._users.update(user)
        # §7.5: đổi mật khẩu xong thu hồi toàn bộ refresh token.
        await self._refresh_tokens.delete_by_user(user.id)
        from app.services.manager_security import (
            revoke_management_access,
        )
        await revoke_management_access(
            self._session, user.id, reason="password_changed"
        )
        return None

    # -- Tự xóa tài khoản (audit pháp lý, mục 2) --------------------------

    @atomic
    async def change_username(
        self, *, user_id: UUID, username: str
    ) -> User:
        """Đổi username: duy nhất, regex chữ thường, cách lần trước
        ít nhất 1 ngày, chưa đủ thì báo ngày được đổi lại."""
        new_username = _validate_username(username)
        # Race đổi username hai lượt song song: khóa dòng user rồi
        # mới kiểm tên hiện tại/cooldown — lượt thua chờ người
        # thắng commit rồi kiểm trên username_changed_at mới nên
        # chạm cooldown 1 lần/ngày như đường tuần tự, không đổi
        # tên hai lần/ngày ghi đè người thắng. Bấm đúp cùng tên
        # thấy tên đích trên dòng khóa nên vẫn no-op.
        user = await self._users.get_by_id(user_id, for_update=True)
        if user is None:
            raise NotFoundError("không có tài khoản")
        if new_username == user.username:
            return user
        now = datetime.now(timezone.utc)
        changed_at = getattr(user, "username_changed_at", None)
        if changed_at is not None:
            if changed_at.tzinfo is None:
                changed_at = changed_at.replace(tzinfo=timezone.utc)
            next_at = changed_at + timedelta(days=1)
            if now < next_at:
                raise UsernameCooldownError(
                    "Bạn chỉ đổi tên đăng nhập 1 lần mỗi ngày, "
                    f"đổi lại được từ {next_at:%d/%m/%Y %H:%M} UTC."
                )
        existing = await self._users.get_by_username(new_username)
        if existing is not None and existing.id != user_id:
            raise UsernameTakenError(
                "Tên đăng nhập này đã được sử dụng."
            )
        user.username = new_username
        user.username_changed_at = now
        try:
            await self._users.update(user)
        except IntegrityError as exc:
            # Race giành tên: unique index chặn, trả 409 trùng tên
            # thay vì 500 (Giám đốc báo 11/12).
            raise UsernameTakenError(
                "Tên đăng nhập này đã được sử dụng."
            ) from exc
        user_cache.invalidate(user_id)
        return user

    @atomic
    async def change_display_name(
        self, *, user_id: UUID, name: str | None
    ) -> User:
        """Đổi tên hiển thị (user.name).

        Khác username: không duy nhất, không cooldown, đổi bất cứ
        lúc nào. Chuẩn hóa khoảng trắng, rỗng -> NULL (xóa tên
        hiển thị, xếp hạng chỉ còn @username), tối đa 100 ký tự
        theo cột DB, chặn ký tự điều khiển.
        """
        cleaned = _clean_display_name(name)
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("không có tài khoản")
        if user.name == cleaned:
            # Audit đợt 4: gửi lại cùng tên là no-op idempotent,
            # không ghi DB/audit/bust cache mỗi lần spam/retry.
            return user
        user.name = cleaned
        await self._users.update(user)
        user_cache.invalidate(user_id)
        return user

    @atomic
    async def set_tour_seen(
        self, *, user_id: UUID, tour_seen: bool
    ) -> User:
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("không có tài khoản")
        if bool(user.tour_seen) == bool(tour_seen):
            # Audit đợt 4: cùng giá trị là no-op, không ghi/audit.
            return user
        user.tour_seen = tour_seen
        await self._users.update(user)
        return user

    @atomic
    async def delete_own_account(
        self, *, user_id: UUID, password: str, avatar_cleanup=None
    ) -> None:
        """Xóa cứng tài khoản của chính user — thứ tự bắt buộc do FK
        trơn (xem thiết kế §4): đọc lại user → kiểm tra mật khẩu
        (trước cả kiểm tra admin cuối để không lộ user có phải admin
        cuối không qua mã lỗi) → chặn admin cuối → xóa tiến độ →
        xóa trạng thái học → xóa từ tự tạo theo trang 500 → xóa dữ
        liệu xếp hạng (ranking_events + ranking_league_members,
        FK trơn — không xóa trước là vỡ FK, DPIA 14/12) → thu hồi
        refresh token → xóa bằng chứng đồng ý → xóa cứng dòng user.
        Ảnh avatar trên R2 do router xóa trước khi gọi service
        (object ngoài DB, không nằm trong transaction này).
        Bằng chứng đồng ý phải xóa tường minh (dù DB có ON DELETE
        CASCADE): khi user bị xóa, ORM đặt ``user_id`` của dòng
        consent đã nạp thành NULL mà cột này NOT NULL nên lỗi FK
        trước khi CASCADE của DB kịp chạy. DB tự xử lý phần còn lại
        theo FK: ``feedbacks.user_id`` SET NULL (nội dung còn lại,
        ẩn danh). Không đụng bảng Kho, không gửi email."""
        user = await self._users.get_by_id(
            user_id, include_deleted=True, include_inactive=True
        )
        if user is None:
            raise AuthenticationError("Tài khoản không còn tồn tại.")
        if user.is_deleted:
            raise ValidationError("Tài khoản này đã bị xóa.")
        if user.is_activated is False:
            # Tài khoản bị khóa → 401 như chưa đăng nhập (quyết (b)
            # 11/12 ~01:52). Router không bao giờ đưa user bị khóa tới
            # đây vì get_current_user đã loại họ (user is None → 401);
            # kiểm tra này để service gọi trực tiếp cũng cho 401,
            # không lộ tài khoản tồn tại/bị khóa.
            raise AuthenticationError("Tài khoản không còn tồn tại.")
        if not await _check_password_async(password, user.password_hash):
            raise AuthenticationError("Mật khẩu không đúng.")
        # Khóa tập admin + đọc lại chính mình sau khóa: admin kia
        # vừa tự xóa/hạ vai ở lượt song song thì kiểm admin-cuối
        # phải thấy trạng thái người thắng, không cùng qua để hệ
        # thống còn 0 admin.
        admins = await self._lock_admins()
        fresh = await self._users.get_by_id(
            user_id, include_deleted=True, include_inactive=True,
            for_update=True,
        )
        if fresh is None:
            raise AuthenticationError("Tài khoản không còn tồn tại.")
        if fresh.is_deleted:
            raise ValidationError("Tài khoản này đã bị xóa.")
        if fresh.is_activated is False:
            raise AuthenticationError("Tài khoản không còn tồn tại.")
        if fresh.password_hash != user.password_hash and not (
            await _check_password_async(password, fresh.password_hash)
        ):
            raise AuthenticationError("Mật khẩu không đúng.")
        user = fresh
        if user.role == "admin" and not self._has_other_admin(
            admins, user.id
        ):
            raise ForbiddenError("Luôn phải còn ít nhất 1 admin.")
        # Ảnh avatar trên R2 (ngoài DB): xóa SAU khi mật khẩu +
        # admin cuối đã qua (sai mật khẩu không mất ảnh), TRƯỚC khi
        # xóa dữ liệu DB — lỗi R2 thì dừng, tài khoản còn nguyên để
        # thử lại; xóa object idempotent nên thử lại an toàn.
        if avatar_cleanup is not None:
            await avatar_cleanup(user)
        # Tiến độ trước từ tự tạo: learning_progress.custom_word_id
        # FK trơn tới custom_words.
        await self._progress.delete_by_user(user.id)
        await self._study_states.delete_by_user(user.id)
        # Từ tự tạo: liệt kê hết theo trang 500 rồi hard_delete từng
        # dòng — include_deleted=True để cả từ đã xóa mềm cũng đi
        # (custom_words.user_id FK trơn: còn 1 dòng là xóa user lỗi
        # FK, kể cả dòng đã xóa mềm).
        page = 0
        customs: list = []
        while True:
            rows = await self._custom_words.list_by_user(
                user.id,
                offset=page * 500,
                limit=500,
                include_deleted=True,
            )
            if not rows:
                break
            customs.extend(rows)
            if len(rows) < 500:
                break
            page += 1
        for cw in customs:
            await self._custom_words.hard_delete(cw)
        # Xếp hạng: FK trơn tới users.id, không ON DELETE CASCADE —
        # tài khoản đã có điểm/league mà không dọn trước thì xóa
        # user vỡ FK và tài khoản không xóa được (DPIA 14/12).
        # Xóa trong cùng session/transaction với phần còn lại.
        from sqlalchemy import delete as _sa_delete

        from app.models import (
            GradeHistory,
            RankingEvent,
            RankingLeagueMember,
        )

        # Lịch sử chấm lưu hết tới khi xóa tài khoản (Chủ tịch
        # 15/12): xóa tường minh cùng transaction, dù FK CASCADE.
        await self._session.execute(
            _sa_delete(GradeHistory).where(
                GradeHistory.user_id == user.id
            )
        )

        await self._session.execute(
            _sa_delete(RankingEvent).where(
                RankingEvent.user_id == user.id
            )
        )
        await self._session.execute(
            _sa_delete(RankingLeagueMember).where(
                RankingLeagueMember.user_id == user.id
            )
        )
        await self._refresh_tokens.delete_by_user(user.id)
        # Bằng chứng đồng ý: xóa tường minh TRƯỚC khi xóa user (dù
        # DB có ON DELETE CASCADE) — ORM đặt user_id của dòng consent
        # đã nạp thành NULL khi user bị xóa, cột NOT NULL nên lỗi FK.
        await self._consents.delete_by_user(user.id)
        await self._users.hard_delete(user)
        user_cache.invalidate(user.id)
        return None

    # -- Quản trị user (Đ15) --------------------------------------------------

    @atomic
    async def create_user_by_admin(
        self,
        *,
        admin_id: UUID,
        email: str,
        password: str,
        name: str | None = None,
        username: str | None = None,
        role: str = "user",
        now: datetime | None = None,
    ) -> User:
        await self._require_admin(admin_id)
        role = _validate_role(role)
        email = _normalize_email(email)
        _validate_email(email)
        _validate_password(password)
        if username is not None:
            username = _validate_username(username)
        name = _clean_display_name(name)
        existing = await self._users.get_by_email(
            email, include_deleted=True, include_inactive=True
        )
        if existing is not None:
            raise ValidationError("Email này đã có tài khoản.")
        username = await self._resolve_username(username, email)
        user = User(
            email=email,
            username=username,
            password_hash=await _hash_password_async(password),
            name=name,
            role=role,
            # Hướng (a), anh duyệt 11/12: admin đánh dấu xác minh
            # ngay — tài khoản đăng nhập được luôn, không cần gửi
            # mail xác minh.
            email_verified_at=_now(now),
            is_deleted=False,
            is_activated=True,
            tour_seen=False,
        )
        try:
            await self._users.add(user)
        except IntegrityError as exc:
            # Race với đăng ký/Admin tạo khác: unique DB chặn insert
            # thua race — trả lỗi trùng rõ như kiểm trước, không 500
            # (tồn dư ghi nhận ở #943).
            await self._raise_user_insert_conflict(
                exc,
                email=email,
                username=username,
                email_error=ValidationError(
                    "Email này đã có tài khoản."
                ),
            )
        return user

    @atomic
    async def delete_user_by_admin(
        self, *, admin_id: UUID, user_id: UUID
    ) -> User:
        admin = await self._require_admin(admin_id)
        target = await self._users.get_by_id(
            user_id, include_deleted=True, include_inactive=True
        )
        if target is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if target.is_deleted:
            raise ValidationError("Tài khoản này đã bị xóa.")
        if target.id == admin.id:
            raise ForbiddenError(
                "Admin không được tự xóa tài khoản của chính mình."
            )
        # Khóa tập admin + đọc lại actor/target sau khóa rồi kiểm
        # lại: lượt song song vừa xóa/hạ admin kia thì không xóa
        # nốt admin cuối, actor vừa bị hạ vai thì không còn quyền.
        admins = await self._lock_admins()
        admin = await self._require_admin(admin_id, for_update=True)
        target = await self._users.get_by_id(
            user_id, include_deleted=True, include_inactive=True,
            for_update=True,
        )
        if target is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if target.is_deleted:
            raise ValidationError("Tài khoản này đã bị xóa.")
        if target.id == admin.id:
            raise ForbiddenError(
                "Admin không được tự xóa tài khoản của chính mình."
            )
        if target.role == "admin" and not self._has_other_admin(
            admins, target.id
        ):
            raise ForbiddenError("Luôn phải còn ít nhất 1 admin.")
        # Phần 2 §3.7: xóa mềm tài khoản — is_deleted + khóa, từ tự
        # tạo của user đó cũng xóa mềm, thu hồi hết refresh token.
        target.is_deleted = True
        target.is_activated = False
        await self._users.update(target)
        page = 0
        customs: list = []
        while True:
            rows = await self._custom_words.list_by_user(
                target.id, offset=page * 500, limit=500
            )
            if not rows:
                break
            customs.extend(rows)
            if len(rows) < 500:
                break
            page += 1
        for cw in customs:
            cw.is_deleted = True
            await self._custom_words.update(cw)
        await self._refresh_tokens.delete_by_user(target.id)
        from app.services.manager_security import (
            revoke_management_access,
        )
        await revoke_management_access(
            self._session, target.id, reason="account_deleted"
        )
        user_cache.invalidate(target.id)
        return target

    async def _require_admin(
        self, admin_id: UUID, *, for_update: bool = False
    ) -> User:
        admin = await self._users.get_by_id(
            admin_id, include_inactive=True, for_update=for_update
        )
        if admin is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if admin.role != "admin":
            raise ForbiddenError("Chỉ admin mới được làm việc này.")
        return admin

    async def _lock_admins(self) -> list[User]:
        """Khóa mọi dòng admin trước khi kiểm admin-cuối.

        Kiểm trên bản chụp không khóa thì hai Admin cuối chạy
        song song (hạ vai/xóa/khóa lẫn nhau, cùng tự xóa) đều
        thấy còn admin kia và cùng qua — còn 0 admin. Khóa tập
        admin tuần tự hóa các lượt; lượt sau kiểm trên trạng thái
        người thắng đã commit.
        """
        return await self._users.list_admins_for_update()

    @staticmethod
    def _has_other_admin(admins: list[User], exclude_id: UUID) -> bool:
        return any(u.id != exclude_id for u in admins)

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
        role = _validate_role(role)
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
        # Khóa tập admin + đọc lại actor/target sau khóa rồi kiểm
        # lại: hai Admin cuối hạ vai lẫn nhau song song thì lượt
        # sau thấy mình đã bị hạ / target là admin cuối và bị
        # chặn, không cùng qua để còn 0 admin.
        admins = await self._lock_admins()
        admin = await self._require_admin(admin_id, for_update=True)
        target = await self._users.get_by_id(
            user_id, include_inactive=True, for_update=True
        )
        if target is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if target.id == admin.id:
            raise ForbiddenError(
                "Admin không được tự hạ vai trò của chính mình."
            )
        if (
            role != "admin"
            and target.role == "admin"
            and not self._has_other_admin(admins, target.id)
        ):
            raise ForbiddenError("Luôn phải còn ít nhất 1 admin.")
        target.role = role
        target.role_version = (target.role_version or 1) + 1
        await self._users.update(target)
        # Đổi role: phiên quản lý/máy tin cậy/refresh cũ chết ngay,
        # không kế thừa tin cậy cho quyền mới.
        from app.services.manager_security import (
            revoke_management_access,
        )
        await revoke_management_access(
            self._session, target.id, reason="role_changed",
            refresh_tokens=True,
        )
        user_cache.invalidate(target.id)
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
        # Khóa tập admin + đọc lại actor/target sau khóa rồi kiểm
        # lại như hạ vai: không khóa nốt admin cuối ở lượt song
        # song, actor vừa bị hạ vai thì không còn quyền.
        admins = await self._lock_admins()
        admin = await self._require_admin(admin_id, for_update=True)
        target = await self._users.get_by_id(
            user_id, include_inactive=True, for_update=True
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
            and not self._has_other_admin(admins, target.id)
        ):
            raise ForbiddenError("Luôn phải còn ít nhất 1 admin.")
        target.is_activated = is_activated
        await self._users.update(target)
        user_cache.invalidate(target.id)
        if not is_activated:
            # Đ15: tài khoản bị khóa thì refresh token bị thu hồi.
            await self._refresh_tokens.delete_by_user(target.id)
            from app.services.manager_security import (
                revoke_management_access,
            )
            await revoke_management_access(
                self._session, target.id, reason="account_locked"
            )
        return target

    # -- Giải mã access JWT ----------------------------------------------------

    def decode_access_token(self, *, token: str) -> AccessClaims:
        return decode_access_token_claims(
            token=token, secret_key=self._secret_key
        )


__all__ = [
    "LOGIN_LOCK_MINUTES",
    "MAX_FAILED_LOGINS",
    "MIN_PASSWORD_LENGTH",
    "PASSWORD_RESET_EXPIRE_HOURS",
    "PASSWORD_RESET_RESEND_SECONDS",
    "REFRESH_TOKEN_EXPIRE_DAYS",
    "AccessClaims",
    "AccountLockedError",
    "AuthenticationError",
    "AuthService",
    "DefaultAuthService",
    "DevMailer",
    "LoginAttemptTracker",
    "LoginResult",
    "Mailer",
    "PasswordResetCooldown",
    "RegisterResult",
    "SentMail",
    "create_access_token",
    "decode_access_token_claims",
]
