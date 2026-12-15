"""Quản lý phiên bản system prompt chatbot (Admin sửa, V38).

- Lưu nháp tạo dòng mới bất biến, không ảnh hưởng bản active.
- Kích hoạt/rollback/khôi phục mặc định đổi đúng một active trong
  một transaction; lịch sử không bị sửa nội dung hay xóa.
- Admin audit ghi cùng transaction, chỉ metadata (version/hash/
  độ dài/trạng thái), tuyệt đối không ghi nội dung prompt.
- Bản active cache RAM 30 giây + invalidate ngay khi kích hoạt;
  ETag theo hash để client revalidate rẻ.
"""

from __future__ import annotations

import hashlib
import time
import unicodedata
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.chatbot_prompt import (
    DEFAULT_PROMPT_LABEL,
    DEFAULT_PROMPT_SHA256,
    DEFAULT_PROMPT_VERSION,
    DEFAULT_SYSTEM_PROMPT,
    PROMPT_MAX_CHARS,
    PROMPT_MIN_CHARS,
)
from app.models.admin_audit import AdminAuditLog
from app.models.chatbot_prompt import ChatbotPromptVersion
from app.services.common import has_format_chars
from app.services.errors import (
    NotFoundError,
    RateLimitedError,
    ValidationError,
)

_CACHE_TTL_SECONDS = 30.0
_cache: dict = {"expires": 0.0, "value": None}

# Audit API spam đợt 3: trần theo Admin (bộ nhớ tiến trình, reset
# khi redeploy như tracker đợt 2) — nháp/kích hoạt dùng thật hiếm,
# spam thì ngập bảng phiên bản + audit + lật active liên tục.
DRAFT_PER_HOUR = 20
ACTIVATE_PER_HOUR = 30
_rate: dict[tuple, list[float]] = {}


def _rate_limit(kind: str, actor_id, per_hour: int) -> None:
    now = time.monotonic()
    key = (kind, str(actor_id))
    hits = [t for t in _rate.get(key, []) if now - t < 3600]
    if len(hits) >= per_hour:
        _rate[key] = hits
        raise RateLimitedError(
            "Thao tác system prompt quá nhanh — thử lại sau."
        )
    hits.append(now)
    _rate[key] = hits
    for stale in [
        k for k, v in _rate.items()
        if not v or now - v[-1] >= 3600
    ]:
        if stale != key:
            del _rate[stale]


def _nfc_strip(value: str | None) -> str:
    # NFC nhu van ban feedback/nghia tu: Admin gui tieng Viet dang
    # NFD (macOS/iOS) thi prompt/label/note luu nguyen van, hash
    # lech ban NFC cung noi dung; cat tran sau NFC de khong cat
    # giua chuoi ket hop. Khong NFKC (fullwidth giu nguyen).
    return unicodedata.normalize("NFC", (value or "").strip())


def validate_prompt(content: str) -> str:
    value = _nfc_strip(content)
    if len(value) < PROMPT_MIN_CHARS:
        raise ValidationError(
            f"System prompt quá ngắn (tối thiểu {PROMPT_MIN_CHARS} ký tự)."
        )
    if len(value) > PROMPT_MAX_CHARS:
        raise ValidationError(
            f"System prompt quá dài (tối đa {PROMPT_MAX_CHARS} ký tự)."
        )
    if "\x00" in value:
        raise ValidationError("System prompt chứa ký tự không hợp lệ.")
    # Ky tu Cf (zero-width/BOM/bidi) vo hinh hoac dao chieu hien
    # thi: Admin ra soat khong thay chi dan an, ban active gui
    # nguyen van cho provider. Chan truoc mutation nhu van ban
    # ngu phap/kien thuc nen (#873/#874), khong tu loai bo.
    if has_format_chars(value):
        raise ValidationError(
            "System prompt chứa ký tự định dạng vô hình/bidi.",
            reason="prompt_format_chars",
        )
    return value


def prompt_sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def serialize(row: ChatbotPromptVersion, *, include_content: bool) -> dict:
    out = {
        "id": str(row.id),
        "version_no": row.version_no,
        "label": row.label,
        "status": row.status,
        "is_default": row.is_default,
        "note": row.note,
        "sha256": row.content_sha256,
        "char_count": len(row.prompt_content),
        "created_by": str(row.created_by) if row.created_by else None,
        "activated_by": (
            str(row.activated_by) if row.activated_by else None
        ),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "activated_at": (
            row.activated_at.isoformat() if row.activated_at else None
        ),
    }
    if include_content:
        out["content"] = row.prompt_content
    return out


def default_payload() -> dict:
    return {
        "id": None,
        "version_no": 0,
        "label": DEFAULT_PROMPT_LABEL,
        "status": "active",
        "is_default": True,
        "note": "Bản đóng gói dự phòng khi DB/mạng lỗi.",
        "sha256": DEFAULT_PROMPT_SHA256,
        "char_count": len(DEFAULT_SYSTEM_PROMPT),
        "created_by": None,
        "activated_by": None,
        "created_at": None,
        "activated_at": None,
        "content": DEFAULT_SYSTEM_PROMPT,
        "prompt_version": DEFAULT_PROMPT_VERSION,
    }


def invalidate_active_cache() -> None:
    _cache["expires"] = 0.0
    _cache["value"] = None


def _audit(session: AsyncSession, *, actor_id, action: str,
           row: ChatbotPromptVersion, ip: str | None) -> None:
    session.add(AdminAuditLog(
        actor_id=actor_id,
        action=action,
        target_type="chatbot_prompt_version",
        target_id=str(row.id),
        summary={
            "version_no": row.version_no,
            "status": row.status,
            "is_default": row.is_default,
            "sha256": row.content_sha256,
            "char_count": len(row.prompt_content),
        },
        ip=(ip or "")[:64] or None,
    ))


async def list_versions(session: AsyncSession) -> list[ChatbotPromptVersion]:
    return list((await session.scalars(
        select(ChatbotPromptVersion)
        .order_by(ChatbotPromptVersion.version_no.desc())
        .limit(100)
    )).all())


async def get_active_row(
    session: AsyncSession,
) -> ChatbotPromptVersion | None:
    return await session.scalar(
        select(ChatbotPromptVersion)
        .where(ChatbotPromptVersion.status == "active")
    )


async def get_active_payload(session: AsyncSession) -> dict:
    now = time.monotonic()
    if _cache["value"] is not None and now < _cache["expires"]:
        return dict(_cache["value"])
    row = await get_active_row(session)
    if row is None:
        payload = default_payload()
    else:
        payload = serialize(row, include_content=True)
        payload["prompt_version"] = (
            DEFAULT_PROMPT_VERSION if row.is_default
            else f"marubatsu-chatbot-system-admin-v{row.version_no}"
        )
    _cache["value"] = dict(payload)
    _cache["expires"] = now + _CACHE_TTL_SECONDS
    return payload


async def create_draft(
    session: AsyncSession, *, content: str, label: str | None,
    note: str | None, actor_id, ip: str | None,
) -> ChatbotPromptVersion:
    value = validate_prompt(content)
    label_clean = _nfc_strip(label)
    note_clean = _nfc_strip(note)
    if has_format_chars(label_clean) or has_format_chars(note_clean):
        raise ValidationError(
            "Nhãn/ghi chú system prompt chứa ký tự định dạng "
            "vô hình/bidi.",
            reason="prompt_format_chars",
        )
    # Đợt 3: nháp trùng hệt nội dung đang draft/active là retry/
    # spam — trả bản cũ, không tạo dòng/audit mới, không tính lượt.
    sha = prompt_sha256(value)
    existing = await session.scalar(
        select(ChatbotPromptVersion).where(
            ChatbotPromptVersion.content_sha256 == sha,
            ChatbotPromptVersion.status.in_(("draft", "active")),
        )
    )
    if existing is not None:
        return existing
    # Khóa tư vấn theo transaction để version_no tăng đơn điệu kể cả
    # hai admin lưu cùng lúc; unique index vẫn là chốt cuối.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(20261214)")
    )
    # Race cùng nội dung: kiểm trùng ở trên chạy trước lock nên hai
    # lượt cùng thấy trống; kiểm lại trong lock, người thua trả
    # nháp người thắng, không tạo dòng/audit/tính lượt thứ hai.
    existing = await session.scalar(
        select(ChatbotPromptVersion).where(
            ChatbotPromptVersion.content_sha256 == sha,
            ChatbotPromptVersion.status.in_(("draft", "active")),
        )
    )
    if existing is not None:
        return existing
    _rate_limit("prompt_draft", actor_id, DRAFT_PER_HOUR)
    next_no = int(await session.scalar(
        select(func.coalesce(func.max(ChatbotPromptVersion.version_no), 0))
    ) or 0) + 1
    row = ChatbotPromptVersion(
        version_no=next_no,
        label=label_clean[:120] or f"Bản nháp {next_no}",
        prompt_content=value,
        content_sha256=prompt_sha256(value),
        status="draft",
        is_default=False,
        note=note_clean[:500] or None,
        created_by=actor_id,
    )
    session.add(row)
    await session.flush()
    _audit(session, actor_id=actor_id,
           action="chatbot_prompt.draft_create", row=row, ip=ip)
    await session.commit()
    await session.refresh(row)
    return row


async def _activate_row(
    session: AsyncSession, row: ChatbotPromptVersion, *,
    actor_id, action: str, ip: str | None,
) -> ChatbotPromptVersion:
    # Đợt 3: kích hoạt lại bản đang active là no-op idempotent —
    # không flip, không audit, không tính lượt.
    if row.status == "active":
        return row
    await session.execute(
        text("SELECT pg_advisory_xact_lock(20261214)")
    )
    # Race bấm đúp kích hoạt cùng bản: kiểm active ở trên chạy
    # trước lock nên lượt thua vẫn thấy draft cũ; đọc lại trong
    # lock, đã active thì no-op, không audit/tính lượt lần hai.
    await session.refresh(row)
    if row.status == "active":
        return row
    _rate_limit("prompt_activate", actor_id, ACTIVATE_PER_HOUR)
    await session.execute(
        update(ChatbotPromptVersion)
        .where(
            ChatbotPromptVersion.status == "active",
            ChatbotPromptVersion.id != row.id,
        )
        .values(status="archived")
    )
    await session.flush()
    row.status = "active"
    row.activated_by = actor_id
    row.activated_at = datetime.now(timezone.utc)
    await session.flush()
    _audit(session, actor_id=actor_id, action=action, row=row, ip=ip)
    await session.commit()
    await session.refresh(row)
    invalidate_active_cache()
    return row


async def activate_version(
    session: AsyncSession, *, version_id: UUID, actor_id,
    ip: str | None,
) -> ChatbotPromptVersion:
    row = await session.get(ChatbotPromptVersion, version_id)
    if row is None:
        raise NotFoundError("Không tìm thấy phiên bản system prompt.")
    return await _activate_row(
        session, row, actor_id=actor_id,
        action="chatbot_prompt.activate", ip=ip,
    )


async def restore_default(
    session: AsyncSession, *, actor_id, ip: str | None,
) -> ChatbotPromptVersion:
    row = await session.scalar(
        select(ChatbotPromptVersion)
        .where(ChatbotPromptVersion.is_default.is_(True))
        .order_by(ChatbotPromptVersion.version_no.asc())
    )
    if row is None:
        # Seed bị xóa tay: tạo lại đúng v12 đóng gói rồi kích hoạt,
        # không bịa nội dung khác.
        row = await create_draft(
            session, content=DEFAULT_SYSTEM_PROMPT,
            label=DEFAULT_PROMPT_LABEL,
            note="Khôi phục mặc định v12 đóng gói.",
            actor_id=actor_id, ip=ip,
        )
        row.is_default = True
        await session.commit()
        await session.refresh(row)
    return await _activate_row(
        session, row, actor_id=actor_id,
        action="chatbot_prompt.restore_default", ip=ip,
    )
