"""Bảo mật Manager/Admin: TOTP step-up, phiên quản lý, máy tin cậy.

Chủ tịch chốt 15/12/2026: đăng nhập/học không 2FA; chỉ vào tab/
endpoint quản lý mới step-up. Máy tin cậy nhớ tới đăng xuất khỏi
máy đó hoặc thu hồi/hạ role; thao tác nhạy cảm vẫn TOTP lại nếu
step-up thật quá 10 phút. Ngưỡng vận hành (mặc định an toàn,
packet mục 9): phiên idle 30 phút, absolute 8 giờ, step-up lại
10 phút, 5 mã sai/5 phút khóa step-up 15 phút.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import (
    ManagementSession,
    ManagerNotification,
    TotpRecoveryCode,
    TrustedDevice,
    User,
    UserTotpCredential,
)
from app.permissions import has_permission
from app.services import user_cache
from app.services.audit import add_audit_in_tx
from app.services.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    StepUpRequiredError,
    ValidationError,
)

MANAGEMENT_COOKIE = "marubatsu_management_session"
TRUSTED_COOKIE = "marubatsu_trusted_device"
IDLE_MINUTES = 30
ABSOLUTE_HOURS = 8
SENSITIVE_STEP_UP_MINUTES = 10
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
ENROLLMENT_MINUTES = 10
RECOVERY_CODE_COUNT = 10
# Cửa sổ chuyển đổi khi xoay token máy tin cậy: request song song
# của cùng trình duyệt dùng token cũ trong vài giây không bị coi
# là sao chép; ngoài cửa sổ thì hủy toàn bộ tin cậy.
TRUSTED_ROTATION_GRACE_SECONDS = 30
# Audit đợt 6: trần chống phình phiên/máy tin cậy/audit.
ENROLL_START_PER_HOUR = 10
RESET_TOTP_PER_HOUR = 10
MAX_ACTIVE_SESSIONS = 10
MAX_TRUSTED_DEVICES = 20
ACTIVITY_COMMIT_SECONDS = 60

_security_rate: dict[tuple, list[float]] = {}


def _security_rate_limit(kind: str, user_id: UUID,
                         per_hour: int) -> None:
    now = time.time()
    key = (kind, user_id)
    hits = [t for t in _security_rate.get(key, [])
            if now - t < 3600]
    if len(hits) >= per_hour:
        _security_rate[key] = hits
        raise RateLimitedError("Thao tác quá nhanh — thử lại sau.")
    hits.append(now)
    _security_rate[key] = hits
    if len(_security_rate) > 1000:
        for stale in [k for k, v in _security_rate.items()
                      if not v or now - v[-1] >= 3600]:
            _security_rate.pop(stale, None)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _new_token() -> str:
    return secrets.token_urlsafe(32)  # 256-bit


# -- Mã hóa secret TOTP at-rest -------------------------------------------
# Authenticated encryption: khóa riêng TOTP_ENCRYPTION_KEY (ngoài
# DB/bản sao lưu); production thiếu khóa riêng thì fail closed khi
# enrollment, dev/test suy ra từ SECRET_KEY với domain separation.
# Keystream HMAC-SHA256(counter) + encrypt-then-MAC; định dạng
# v1.<nonce b64>.<ciphertext b64>.<mac b64>.


def _encryption_key() -> bytes:
    configured = (settings.totp_encryption_key or "").strip()
    if configured:
        return hashlib.sha256(
            b"marubatsu-totp-v1\0" + configured.encode()
        ).digest()
    if settings.app_env.lower() in ("production", "prod"):
        raise ValidationError(
            "Chưa cấu hình khóa mã hóa 2FA trên máy chủ.",
            reason="totp_key_missing",
        )
    return hashlib.sha256(
        b"marubatsu-totp-dev-v1\0" + settings.secret_key.encode()
    ).digest()


def encrypt_secret(plaintext: bytes) -> str:
    key = _encryption_key()
    nonce = os.urandom(16)
    stream = b""
    counter = 0
    while len(stream) < len(plaintext):
        stream += hmac.new(
            key, b"enc" + nonce + struct.pack(">I", counter),
            hashlib.sha256,
        ).digest()
        counter += 1
    cipher = bytes(a ^ b for a, b in zip(plaintext, stream))
    mac = hmac.new(
        key, b"mac" + nonce + cipher, hashlib.sha256
    ).digest()
    enc = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
    return f"v1.{enc(nonce)}.{enc(cipher)}.{enc(mac)}"


def decrypt_secret(payload: str) -> bytes:
    key = _encryption_key()
    try:
        version, nonce_s, cipher_s, mac_s = payload.split(".")
        if version != "v1":
            raise ValueError
        dec = lambda s: base64.urlsafe_b64decode(
            s + "=" * (-len(s) % 4)
        )
        nonce, cipher, mac = dec(nonce_s), dec(cipher_s), dec(mac_s)
    except Exception as exc:
        raise ValidationError(
            "Dữ liệu 2FA không đọc được.", reason="totp_corrupt"
        ) from exc
    expected = hmac.new(
        key, b"mac" + nonce + cipher, hashlib.sha256
    ).digest()
    if not hmac.compare_digest(mac, expected):
        raise ValidationError(
            "Dữ liệu 2FA không đọc được.", reason="totp_corrupt"
        )
    stream = b""
    counter = 0
    while len(stream) < len(cipher):
        stream += hmac.new(
            key, b"enc" + nonce + struct.pack(">I", counter),
            hashlib.sha256,
        ).digest()
        counter += 1
    return bytes(a ^ b for a, b in zip(cipher, stream))


# -- TOTP RFC 6238 ----------------------------------------------------------


def totp_code(secret: bytes, step: int) -> str:
    digest = hmac.new(
        secret, struct.pack(">Q", step), hashlib.sha1
    ).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def verify_totp(secret: bytes, code: str,
                last_used_step: int | None = None) -> int | None:
    """Trả step khớp (±1 bước lệch giờ), None nếu sai/replay."""
    code = (code or "").strip().replace(" ", "")
    if len(code) != 6 or not code.isdigit():
        return None
    current = int(time.time()) // 30
    for step in (current - 1, current, current + 1):
        if last_used_step is not None and step <= last_used_step:
            continue
        if hmac.compare_digest(totp_code(secret, step), code):
            return step
    return None


def _recovery_code() -> str:
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def _recovery_hash(code: str) -> str:
    normalized = (code or "").strip().upper().replace("-", "").replace(" ", "")
    return hashlib.sha256(
        b"marubatsu-recovery-v1\0" + normalized.encode()
    ).hexdigest()


async def notify(session: AsyncSession, user_ids, *, kind: str,
                 title: str, body: str | None = None,
                 target_type: str | None = None,
                 target_id=None) -> None:
    for user_id in dict.fromkeys(user_ids):
        if user_id is None:
            continue
        session.add(ManagerNotification(
            user_id=user_id, kind=kind, title=title[:200],
            body=(body or "")[:1000] or None,
            target_type=target_type,
            target_id=str(target_id)[:64] if target_id else None,
        ))


async def admin_ids(session: AsyncSession) -> list[UUID]:
    return list((await session.scalars(
        select(User.id).where(
            User.role == "admin", User.is_deleted.is_(False),
            User.is_activated.is_(True),
        )
    )).all())


async def revoke_management_access(
    session: AsyncSession, user_id: UUID, *, reason: str,
    refresh_tokens: bool = False,
) -> None:
    """Hủy phiên quản lý + máy tin cậy ngay (cùng transaction caller)."""
    now = _now()
    await session.execute(
        update(ManagementSession)
        .where(
            ManagementSession.user_id == user_id,
            ManagementSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    await session.execute(
        update(TrustedDevice)
        .where(
            TrustedDevice.user_id == user_id,
            TrustedDevice.revoked_at.is_(None),
        )
        .values(revoked_at=now, revoke_reason=reason[:100])
    )
    if refresh_tokens:
        from app.models import RefreshToken
        await session.execute(
            delete(RefreshToken).where(
                RefreshToken.user_id == user_id
            )
        )
    user_cache.invalidate(user_id)


class ManagerSecurityService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _credential(self, user_id: UUID,
                          create: bool = False,
                          for_update: bool = False
                          ) -> UserTotpCredential | None:
        if for_update:
            # Race replay 2FA: khóa dòng + nạp trạng thái người
            # thắng đã commit (last_used_step/pending/đếm lần sai)
            # trước khi kiểm mã dùng-một-lần.
            row = await self.session.get(
                UserTotpCredential, user_id,
                with_for_update=True, populate_existing=True)
        else:
            row = await self.session.get(UserTotpCredential, user_id)
        if row is None and create:
            row = UserTotpCredential(user_id=user_id)
            self.session.add(row)
            await self.session.flush()
        return row

    async def status(self, user: User) -> dict:
        cred = await self._credential(user.id)
        remaining = 0
        if cred is not None:
            remaining = len((await self.session.scalars(
                select(TotpRecoveryCode.id).where(
                    TotpRecoveryCode.user_id == user.id,
                    TotpRecoveryCode.used_at.is_(None),
                )
            )).all())
        return {
            "role": user.role,
            "totp_enabled": bool(cred and cred.enabled_at),
            "enabled": bool(cred and cred.enabled_at),
            "totp_enrolled": bool(cred and cred.enabled_at),
            "recovery_codes_remaining": remaining,
            "locked_until": _aware(cred.locked_until) if cred else None,
        }

    async def enroll_start(self, user: User) -> dict:
        if user.role not in ("manager", "admin"):
            raise ForbiddenError("Chỉ Manager/Admin bật 2FA quản lý.")
        _security_rate_limit(
            "enroll_start", user.id, ENROLL_START_PER_HOUR)
        # Race enroll-start: advisory lock theo user tuần tự hóa
        # lượt tạo dòng credential đầu tiên (chưa có dòng để khóa
        # FOR UPDATE, hai lượt song song cùng insert PK user_id
        # thành 500), rồi khóa dòng + nạp trạng thái người thắng
        # trước khi kiểm enabled_at — enroll-confirm song song đã
        # bật 2FA thì bị chặn như tuần tự, không ghi pending lên
        # credential đã bật để confirm lại né reset. Thứ tự khóa
        # advisory -> credential, không đường ngược.
        await self.session.execute(text(
            "SELECT pg_advisory_xact_lock("
            f"hashtext('totp-enroll:{user.id}'))"
        ))
        cred = await self._credential(
            user.id, create=True, for_update=True)
        if cred.enabled_at:
            raise ConflictError("2FA đã bật; reset trước khi bật lại.")
        secret = os.urandom(20)
        cred.pending_ciphertext = encrypt_secret(secret)
        cred.pending_expires_at = _now() + timedelta(
            minutes=ENROLLMENT_MINUTES
        )
        add_audit_in_tx(
            self.session, actor_id=user.id,
            action="manager.2fa.enroll_start",
            target_type="user", target_id=user.id,
            summary={"role": user.role},
        )
        await self.session.commit()
        encoded = base64.b32encode(secret).decode().rstrip("=")
        label = f"Marubatsu:{user.username or 'manager'}"
        return {
            "secret": encoded,
            "otpauth_url": (
                f"otpauth://totp/{label}?secret={encoded}"
                "&issuer=Marubatsu&algorithm=SHA1&digits=6&period=30"
            ),
            "expires_in_minutes": ENROLLMENT_MINUTES,
        }

    async def enroll_confirm(self, user: User, code: str) -> dict:
        cred = await self._credential(user.id, for_update=True)
        if cred is None or not cred.pending_ciphertext:
            raise ValidationError("Chưa bắt đầu bật 2FA.")
        if _aware(cred.pending_expires_at) and _aware(
            cred.pending_expires_at
        ) < _now():
            raise ValidationError("Mã bật 2FA đã hết hạn, bắt đầu lại.")
        if _aware(cred.locked_until) and _aware(
            cred.locked_until
        ) > _now():
            raise RateLimitedError(
                "Step-up đang khóa tạm do nhập sai nhiều lần.")
        secret = decrypt_secret(cred.pending_ciphertext)
        step = verify_totp(secret, code)
        if step is None:
            await self._register_failure(user, cred)
            raise ValidationError("Mã 2FA không đúng.")
        cred.secret_ciphertext = cred.pending_ciphertext
        cred.pending_ciphertext = None
        cred.pending_expires_at = None
        cred.enabled_at = _now()
        cred.last_used_step = step
        cred.failed_attempts = 0
        cred.locked_until = None
        codes = await self._issue_recovery_codes(user.id)
        add_audit_in_tx(
            self.session, actor_id=user.id,
            action="manager.2fa.enabled", target_type="user",
            target_id=user.id, summary={"role": user.role},
        )
        await self.session.commit()
        return {"recovery_codes": codes}

    async def _issue_recovery_codes(self, user_id: UUID) -> list[str]:
        old = (await self.session.scalars(
            select(TotpRecoveryCode).where(
                TotpRecoveryCode.user_id == user_id,
                TotpRecoveryCode.used_at.is_(None),
            )
        )).all()
        for row in old:
            row.used_at = _now()
        codes = [_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]
        for code in codes:
            self.session.add(TotpRecoveryCode(
                user_id=user_id, code_hash=_recovery_hash(code)
            ))
        return codes

    async def _register_failure(self, user: User,
                                cred: UserTotpCredential) -> None:
        cred.failed_attempts = (cred.failed_attempts or 0) + 1
        locked = cred.failed_attempts >= MAX_FAILED_ATTEMPTS
        if locked:
            cred.locked_until = _now() + timedelta(
                minutes=LOCKOUT_MINUTES
            )
            cred.failed_attempts = 0
        add_audit_in_tx(
            self.session, actor_id=user.id,
            action="manager.2fa.step_up_failed",
            target_type="user", target_id=user.id,
            summary={"locked": locked},
        )
        if locked:
            await notify(
                self.session, await admin_ids(self.session),
                kind="manager.2fa.locked",
                title="Step-up quản lý bị khóa tạm",
                body="Một tài khoản quản lý nhập sai mã nhiều lần.",
            )
        await self.session.commit()

    async def _verify_code(self, user: User, code: str) -> bool:
        """TOTP hoặc recovery code; True nếu là step-up thật."""
        cred = await self._credential(user.id, for_update=True)
        if cred is None or not cred.enabled_at or not cred.secret_ciphertext:
            raise StepUpRequiredError(
                "Chưa bật 2FA — bật 2FA trước khi vào quản lý."
            )
        if _aware(cred.locked_until) and _aware(cred.locked_until) > _now():
            raise RateLimitedError(
                "Step-up đang khóa tạm do nhập sai nhiều lần."
            )
        secret = decrypt_secret(cred.secret_ciphertext)
        step = verify_totp(secret, code, cred.last_used_step)
        if step is not None:
            cred.last_used_step = step
            cred.failed_attempts = 0
            return True
        # Recovery code: dùng một lần rồi cháy.
        row = await self.session.scalar(
            select(TotpRecoveryCode).where(
                TotpRecoveryCode.user_id == user.id,
                TotpRecoveryCode.code_hash == _recovery_hash(code),
                TotpRecoveryCode.used_at.is_(None),
            )
        )
        if row is not None:
            row.used_at = _now()
            cred.failed_attempts = 0
            add_audit_in_tx(
                self.session, actor_id=user.id,
                action="manager.2fa.recovery_used",
                target_type="user", target_id=user.id, summary={},
            )
            return True
        await self._register_failure(user, cred)
        raise ValidationError("Mã 2FA không đúng.")

    async def _lock_user_row(self, user_id: UUID) -> User:
        """Khóa dòng user + nạp trạng thái người thắng đã commit.

        Mọi đường thu hồi (thu hồi/hạ vai, khóa/xóa tài khoản,
        đăng xuất mọi máy, đổi/đặt lại mật khẩu) khóa dòng user
        rồi mới revoke_management_access cập nhật theo user.
        Mở phiên không khóa dòng này thì phiên/máy tin cậy vừa
        chèn chưa commit không bị lượt thu hồi song song nhìn
        thấy, sống sót qua thu hồi và hồi sinh khi cấp lại
        Manager (role_snapshot/role_at_grant khớp lại).
        """
        row = await self.session.get(
            User, user_id,
            with_for_update=True, populate_existing=True)
        if (
            row is None or row.is_deleted
            or row.is_activated is False
            or row.role not in ("manager", "admin")
        ):
            raise StepUpRequiredError()
        return row

    async def _open_session(self, user: User, *,
                            via_trusted: bool) -> tuple[str, ManagementSession]:
        # Race thu hồi quyền: khóa dòng user + kiểm lại vai trên
        # trạng thái người thắng trước khi chèn phiên; lượt thu
        # hồi sau phải chờ phiên commit rồi thu hồi cả phiên
        # vừa mở như đường tuần tự. Step-up giữ khóa credential
        # trước khóa user, máy tin cậy khóa user trước device —
        # không đường ngược với thu hồi vai (user -> device).
        fresh = await self._lock_user_row(user.id)
        # Race trần phiên: step-up được tuần tự hóa bởi khóa
        # credential nhưng mở qua hai máy tin cậy khác nhau (mỗi
        # lượt chỉ khóa dòng device của mình) hoặc step-up chạy
        # đua máy tin cậy thì truy vấn thu hồi vượt trần chạy
        # trên bản chụp không thấy phiên người thắng chưa commit,
        # phiên thứ 11+ cùng sống. Advisory lock theo user tuần
        # tự hóa insert + thu hồi vượt trần trong transaction.
        await self.session.execute(text(
            "SELECT pg_advisory_xact_lock("
            f"hashtext('mgmt-session:{user.id}'))"
        ))
        raw = _new_token()
        now = _now()
        row = ManagementSession(
            user_id=user.id, token_hash=_token_hash(raw),
            role_snapshot=fresh.role,
            last_step_up_at=None if via_trusted else now,
            via_trusted_device=via_trusted,
            created_at=now, last_activity_at=now,
            absolute_expires_at=now + timedelta(hours=ABSOLUTE_HOURS),
        )
        self.session.add(row)
        await self.session.flush()
        # Audit đợt 6: giữ tối đa MAX_ACTIVE_SESSIONS phiên mới
        # nhất/user, phiên cũ hơn bị thu hồi (spam step-up/trusted
        # không phình bảng phiên).
        stale_ids = list((await self.session.scalars(
            select(ManagementSession.id).where(
                ManagementSession.user_id == user.id,
                ManagementSession.revoked_at.is_(None),
                ManagementSession.id != row.id,
            ).order_by(
                ManagementSession.last_activity_at.desc(),
                ManagementSession.created_at.desc(),
            ).offset(MAX_ACTIVE_SESSIONS - 1)
        )).all())
        if stale_ids:
            await self.session.execute(
                update(ManagementSession).where(
                    ManagementSession.id.in_(stale_ids))
                .values(revoked_at=now))
        return raw, row

    async def step_up(self, user: User, code: str, *,
                      remember_device: bool = False,
                      device_label: str | None = None) -> dict:
        if user.role not in ("manager", "admin"):
            raise ForbiddenError("Tài khoản không có quyền quản lý.")
        await self._verify_code(user, code)
        raw, row = await self._open_session(user, via_trusted=False)
        trusted_raw = None
        if remember_device:
            # Audit đợt 6: trần máy tin cậy/user, cũ nhất bị thu
            # hồi khi vượt trần.
            active = list((await self.session.scalars(
                select(TrustedDevice).where(
                    TrustedDevice.user_id == user.id,
                    TrustedDevice.revoked_at.is_(None),
                ).order_by(TrustedDevice.created_at.asc())
            )).all())
            for old in active[:max(
                    0, len(active) - MAX_TRUSTED_DEVICES + 1)]:
                old.revoked_at = _now()
                old.revoke_reason = "trusted_device_cap"
            trusted_raw = _new_token()
            self.session.add(TrustedDevice(
                user_id=user.id, token_hash=_token_hash(trusted_raw),
                device_label=(device_label or "").strip()[:100] or None,
                role_at_grant=user.role,
            ))
        add_audit_in_tx(
            self.session, actor_id=user.id,
            action="manager.session.step_up", target_type="user",
            target_id=user.id,
            summary={"role": user.role,
                     "remember_device": remember_device},
        )
        if remember_device:
            await notify(
                self.session, [user.id],
                kind="manager.trusted_device.created",
                title="Đã nhớ một máy tin cậy mới",
                body="Nếu không phải bạn, thu hồi máy tin cậy ngay.",
            )
        await self.session.commit()
        await self.session.refresh(row)
        return {"session_token": raw, "trusted_token": trusted_raw,
                "session": row}

    async def open_via_trusted(self, user: User,
                               trusted_raw: str | None) -> dict:
        if not trusted_raw:
            raise StepUpRequiredError()
        digest = _token_hash(trusted_raw)
        # Race thu hồi quyền: khóa dòng user trước device (thứ
        # tự khớp thu hồi vai user -> device, tránh deadlock) +
        # kiểm lại vai người thắng trước khi xoay token/mở phiên.
        fresh = await self._lock_user_row(user.id)
        # Race mở phiên máy tin cậy: khóa dòng + nạp trạng thái
        # người thắng đã commit trước khi kiểm/xoay token dùng-
        # một-lần. Hai lượt song song cùng token: lượt thua chờ
        # khóa, token đã xoay nên tra hiện tại không còn khớp và
        # rơi xuống nhánh previous (thử lại trong cửa sổ chuyển
        # đổi) như đường tuần tự, thay vì xoay/mở phiên lần hai.
        device = await self.session.scalar(
            select(TrustedDevice).where(
                TrustedDevice.token_hash == digest
            ).with_for_update().execution_options(
                populate_existing=True)
        )
        if device is None:
            # Token cũ đã xoay: trong cửa sổ chuyển đổi thì coi như
            # request song song cùng máy, ngoài cửa sổ là sao chép.
            stale = await self.session.scalar(
                select(TrustedDevice).where(
                    TrustedDevice.previous_token_hash == digest
                ).with_for_update().execution_options(
                    populate_existing=True)
            )
            if stale is not None and stale.user_id == user.id:
                if stale.revoked_at is not None and \
                        stale.revoke_reason == "trusted_token_reuse":
                    # Người thắng race dùng lại đã thu hồi + audit
                    # + thông báo; không làm lại lần hai.
                    raise StepUpRequiredError()
                if _aware(stale.previous_valid_until) and _aware(
                    stale.previous_valid_until
                ) > _now() and stale.revoked_at is None:
                    raise StepUpRequiredError(
                        "Máy tin cậy vừa xoay token — thử lại."
                    )
                await revoke_management_access(
                    self.session, user.id,
                    reason="trusted_token_reuse",
                )
                add_audit_in_tx(
                    self.session, actor_id=user.id,
                    action="manager.trusted_device.reuse_detected",
                    target_type="user", target_id=user.id, summary={},
                )
                await notify(
                    self.session,
                    [user.id, *await admin_ids(self.session)],
                    kind="manager.trusted_device.reuse",
                    title="Phát hiện dùng lại token máy tin cậy",
                    body="Toàn bộ máy tin cậy và phiên quản lý đã hủy.",
                )
                await self.session.commit()
            raise StepUpRequiredError()
        if (
            device.user_id != user.id or device.revoked_at is not None
            or device.role_at_grant != fresh.role
        ):
            raise StepUpRequiredError()
        # Xoay token mỗi lần dùng hợp lệ.
        new_raw = _new_token()
        device.previous_token_hash = device.token_hash
        device.previous_valid_until = _now() + timedelta(
            seconds=TRUSTED_ROTATION_GRACE_SECONDS
        )
        device.token_hash = _token_hash(new_raw)
        device.last_used_at = _now()
        raw, row = await self._open_session(user, via_trusted=True)
        add_audit_in_tx(
            self.session, actor_id=user.id,
            action="manager.session.trusted_open",
            target_type="trusted_device", target_id=device.id,
            summary={"role": user.role},
        )
        await self.session.commit()
        await self.session.refresh(row)
        return {"session_token": raw, "trusted_token": new_raw,
                "session": row}

    async def current_session(
        self, user: User, raw: str | None, *, sensitive: bool = False
    ) -> ManagementSession:
        if not raw:
            raise StepUpRequiredError()
        row = await self.session.scalar(
            select(ManagementSession).where(
                ManagementSession.token_hash == _token_hash(raw)
            )
        )
        now = _now()
        if (
            row is None or row.user_id != user.id
            or row.revoked_at is not None
            or row.role_snapshot != user.role
            or user.role not in ("manager", "admin")
            or _aware(row.absolute_expires_at) <= now
            or _aware(row.last_activity_at) + timedelta(
                minutes=IDLE_MINUTES
            ) <= now
        ):
            raise StepUpRequiredError()
        if sensitive:
            last = _aware(row.last_step_up_at)
            if last is None or last + timedelta(
                minutes=SENSITIVE_STEP_UP_MINUTES
            ) <= now:
                raise StepUpRequiredError(
                    "Thao tác nhạy cảm cần nhập lại mã 2FA."
                )
        # Audit đợt 6: chỉ ghi activity tối đa 1 lần/phút/phiên
        # (idle 30 phút vẫn đúng trong sai số 1 phút).
        if _aware(row.last_activity_at) + timedelta(
                seconds=ACTIVITY_COMMIT_SECONDS) <= now:
            row.last_activity_at = now
            await self.session.commit()
            await self.session.refresh(row)
        return row

    async def confirm_sensitive(self, user: User, raw: str | None,
                                code: str) -> ManagementSession:
        """Nhập lại mã cho thao tác nhạy cảm trong phiên hiện có."""
        row = await self.current_session(user, raw)
        await self._verify_code(user, code)
        row.last_step_up_at = _now()
        row.last_activity_at = _now()
        add_audit_in_tx(
            self.session, actor_id=user.id,
            action="manager.session.sensitive_step_up",
            target_type="user", target_id=user.id, summary={},
        )
        await self.session.commit()
        await self.session.refresh(row)
        return row

    async def close_session(self, user: User, raw: str | None, *,
                            forget_device: bool = False,
                            trusted_raw: str | None = None) -> None:
        changed = 0
        if raw:
            result = await self.session.execute(
                update(ManagementSession)
                .where(
                    ManagementSession.token_hash == _token_hash(raw),
                    ManagementSession.user_id == user.id,
                    ManagementSession.revoked_at.is_(None),
                )
                .values(revoked_at=_now())
            )
            changed += result.rowcount or 0
        if forget_device and trusted_raw:
            result = await self.session.execute(
                update(TrustedDevice)
                .where(
                    TrustedDevice.token_hash == _token_hash(trusted_raw),
                    TrustedDevice.user_id == user.id,
                    TrustedDevice.revoked_at.is_(None),
                )
                .values(revoked_at=_now(),
                        revoke_reason="logout_this_device")
            )
            changed += result.rowcount or 0
        if not changed:
            # Audit đợt 6: đóng phiên lặp/không phiên là no-op.
            return
        add_audit_in_tx(
            self.session, actor_id=user.id,
            action="manager.session.closed", target_type="user",
            target_id=user.id,
            summary={"forget_device": forget_device},
        )
        await self.session.commit()

    async def list_trusted_devices(self, user: User) -> list[dict]:
        rows = (await self.session.scalars(
            select(TrustedDevice)
            .where(
                TrustedDevice.user_id == user.id,
                TrustedDevice.revoked_at.is_(None),
            )
            .order_by(TrustedDevice.created_at.desc())
        )).all()
        return [{
            "id": str(r.id), "device_label": r.device_label,
            "created_at": _aware(r.created_at),
            "last_used_at": _aware(r.last_used_at),
            "role_at_grant": r.role_at_grant,
        } for r in rows]

    async def revoke_trusted_device(self, user: User,
                                    device_id: UUID) -> None:
        row = await self.session.get(TrustedDevice, device_id)
        if row is None or row.user_id != user.id:
            raise NotFoundError("Không có máy tin cậy này.")
        if row.revoked_at is not None:
            return
        row.revoked_at = _now()
        row.revoke_reason = "revoked_by_owner"
        add_audit_in_tx(
            self.session, actor_id=user.id,
            action="manager.trusted_device.revoked",
            target_type="trusted_device", target_id=row.id, summary={},
        )
        await self.session.commit()

    async def revoke_all_trusted_devices(self, user: User) -> None:
        # Chỉ hủy máy tin cậy; phiên quản lý đã step-up thật hiện
        # tại vẫn dùng tới hết hạn/đóng phiên.
        active = await self.session.scalar(
            select(func.count()).select_from(TrustedDevice).where(
                TrustedDevice.user_id == user.id,
                TrustedDevice.revoked_at.is_(None)))
        if not active:
            return
        await self.session.execute(
            update(TrustedDevice)
            .where(
                TrustedDevice.user_id == user.id,
                TrustedDevice.revoked_at.is_(None),
            )
            .values(revoked_at=_now(),
                    revoke_reason="revoked_all_by_owner")
        )
        add_audit_in_tx(
            self.session, actor_id=user.id,
            action="manager.trusted_device.revoked_all",
            target_type="user", target_id=user.id, summary={},
        )
        await notify(
            self.session, [user.id],
            kind="manager.trusted_device.revoked_all",
            title="Đã thu hồi mọi máy tin cậy", body=None,
        )
        await self.session.commit()

    async def reset_totp(self, actor: User, target_id: UUID,
                         reason: str) -> None:
        """Admin khác reset hộ; không tự reset, không reset Admin
        cuối cùng bởi chính họ (actor != target đã chặn)."""
        if actor.role != "admin":
            raise ForbiddenError("Chỉ Admin reset 2FA hộ.")
        if actor.id == target_id:
            raise ForbiddenError("Không tự reset 2FA của mình.")
        if not (reason or "").strip():
            raise ValidationError("Cần lý do reset 2FA.")
        _security_rate_limit(
            "reset_totp", actor.id, RESET_TOTP_PER_HOUR)
        target = await self.session.get(User, target_id)
        if target is None or target.is_deleted:
            raise NotFoundError("Không có tài khoản này.")
        # Race reset 2FA: advisory lock cùng khóa enroll-start
        # tuần tự hóa lượt tạo dòng credential đầu tiên (hai Admin
        # reset cùng target chưa có dòng song song cùng insert PK
        # user_id thành 500), rồi khóa dòng credential + nạp
        # trạng thái người thắng trước khi xóa/thu hồi —
        # enroll-confirm/step-up song song đã commit thì reset xóa
        # credential/recovery code người thắng và thu hồi cả phiên
        # vừa mở, thay vì ghi trên bản chụp cũ để phiên sống sót
        # qua reset. Thứ tự khóa advisory -> credential như
        # enroll-start, không đường ngược.
        await self.session.execute(text(
            "SELECT pg_advisory_xact_lock("
            f"hashtext('totp-enroll:{target_id}'))"
        ))
        cred = await self._credential(
            target_id, create=True, for_update=True)
        # Race mở phiên máy tin cậy: đường đó khóa dòng user
        # trước khi chèn phiên, reset không khóa dòng này thì
        # phiên vừa chèn chưa commit sống sót qua lượt thu hồi
        # dưới. Khóa sau credential (thứ tự credential -> user
        # như step-up), không đường ngược.
        await self.session.get(
            User, target_id,
            with_for_update=True, populate_existing=True)
        cred.secret_ciphertext = None
        cred.pending_ciphertext = None
        cred.pending_expires_at = None
        cred.enabled_at = None
        cred.last_used_step = None
        cred.failed_attempts = 0
        cred.locked_until = None
        codes = (await self.session.scalars(
            select(TotpRecoveryCode).where(
                TotpRecoveryCode.user_id == target_id,
                TotpRecoveryCode.used_at.is_(None),
            )
        )).all()
        for row in codes:
            row.used_at = _now()
        await revoke_management_access(
            self.session, target_id, reason="totp_reset"
        )
        add_audit_in_tx(
            self.session, actor_id=actor.id,
            action="manager.2fa.reset_by_admin",
            target_type="user", target_id=target_id,
            summary={"reason": reason.strip()[:500],
                     "target_role": target.role},
        )
        await notify(
            self.session,
            [target_id, *await admin_ids(self.session)],
            kind="manager.2fa.reset",
            title="2FA quản lý đã được reset",
            body="Bật lại 2FA trước khi vào tab quản lý.",
        )
        await self.session.commit()

    async def regenerate_recovery(self, user: User,
                                  code: str) -> dict:
        await self._verify_code(user, code)
        codes = await self._issue_recovery_codes(user.id)
        add_audit_in_tx(
            self.session, actor_id=user.id,
            action="manager.2fa.recovery_regenerated",
            target_type="user", target_id=user.id, summary={},
        )
        await self.session.commit()
        return {"recovery_codes": codes}
