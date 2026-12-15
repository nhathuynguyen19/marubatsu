"""FeedbackService — phản hồi của user gửi cho admin (bảng feedbacks, V4).

- Gửi: user đã đăng nhập; type ∈ bug/suggestion/question/other;
  content 1–5000 ký tự (sau khi cắt khoảng trắng hai đầu).
- Chống spam: tối đa 10 phản hồi / giờ / user (giám đốc giao 10/12).
- Xem: user chỉ xem feedback của chính mình; admin xem tất cả + lọc
  theo status/type/user_id; xem 1 feedback thì admin hoặc chính chủ.
- Sửa: chỉ admin — đổi status và/hoặc admin_reply; service đóng dấu
  updated_at bằng giờ Python (như WordService đóng dấu edited_at) —
  onupdate ở model chỉ là lưới an toàn ở DB. Đóng dấu bằng Python
  để tránh lỗi MissingGreenlet khi FastAPI serialize response: cột
  onupdate bị expire sau flush, serialize phải lazy-load ngoài
  async context thì 500 (bắt được khi kiểm live 12:57, 10/12).
- Không có endpoint xóa (anh không yêu cầu).
"""

from __future__ import annotations

import hashlib
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Feedback
from app.repositories.protocols import FeedbackRepository
from .common import (
    FEEDBACK_STATUSES,
    FEEDBACK_TYPES,
    ServiceBase,
    atomic,
)
from .errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)


def _nfc_strip(value: str | None) -> str:
    """Strip + NFC nhu cac duong ghi van ban khac (#844/#847/#849):
    cung mot noi dung tieng Viet/tieng Nhat dang NFD (macOS/iOS)
    va NFC luu mot dang duy nhat, khoa loc Admin khop dong da luu.
    Khoang trang ben trong giu nguyen, khong NFKC."""
    return unicodedata.normalize("NFC", (value or "").strip())

# Chống spam: tối đa 10 phản hồi / giờ / user.
MAX_FEEDBACK_PER_HOUR = 10
_FEEDBACK_WINDOW = timedelta(hours=1)
MAX_CONTENT_LENGTH = 5000

# Audit API spam đợt 3: góp ý khách trùng hệt từ cùng client trong
# 2 phút là double-click/retry/spam — chặn, không tạo dòng mới.
# Bộ nhớ tiến trình (reset khi redeploy) như tracker đợt 2; không
# lưu IP vào DB. Người đã đăng nhập dedupe theo dòng thật của mình.
_GUEST_DUP_WINDOW_SECONDS = 120.0
_guest_recent: dict[tuple[str, str], float] = {}


def _feedback_fingerprint(type_: str, content: str, page, ctx_t, ctx_i):
    raw = "\x1f".join(
        [type_, content, page or "", ctx_t or "", ctx_i or ""]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

# Sentinel phân biệt "không truyền" với "truyền None (= xóa giá trị)".
_UNSET: object = object()


class FeedbackService(Protocol):
    """Gửi + xem + xử lý phản hồi (bảng feedbacks)."""

    async def create_feedback(
        self, user_id: UUID | None, *, type: str, content: str,
        page: str | None = None,
        context_type: str | None = None,
        context_id: str | None = None,
        client_key: str | None = None,
    ) -> Feedback:
        """User gửi phản hồi mới (mặc định status='new')."""
        ...

    async def list_mine(
        self, user_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Feedback]:
        """Feedback của chính user, mới nhất trước."""
        ...

    async def list_all(
        self,
        *,
        status: str | None = None,
        type: str | None = None,
        user_id: UUID | None = None,
        page: str | None = None,
        context_type: str | None = None,
        context_id: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Feedback]:
        """Mọi feedback cho admin, mới nhất trước, lọc tùy chọn."""
        ...

    async def get_feedback(
        self,
        feedback_id: UUID,
        *,
        user_id: UUID,
        is_admin: bool = False,
    ) -> Feedback:
        """Xem 1 feedback — admin hoặc chính người gửi."""
        ...

    async def update_feedback(
        self,
        feedback_id: UUID,
        *,
        status: str | None | object = _UNSET,
        admin_reply: str | None | object = _UNSET,
        is_admin: bool = False,
        actor_id: UUID | None = None,
        actor_role: str | None = None,
    ) -> Feedback:
        """Admin đổi status và/hoặc admin_reply."""
        ...


class DefaultFeedbackService(ServiceBase):
    """Bản cài đặt duy nhất — qua FeedbackRepository (V4)."""

    def __init__(
        self, session: AsyncSession, *, feedbacks: FeedbackRepository
    ) -> None:
        super().__init__(session)
        self._feedbacks = feedbacks

    @atomic
    async def create_feedback(
        self, user_id: UUID | None, *, type: str, content: str,
        page: str | None = None,
        context_type: str | None = None,
        context_id: str | None = None,
        client_key: str | None = None,
    ) -> Feedback:
        # Enum canonical chữ thường: strip như khóa lọc Admin,
        # nhưng giữ hoa thường/khoảng trắng bên trong để vẫn lỗi.
        if isinstance(type, str):
            type = type.strip()
        if type not in FEEDBACK_TYPES:
            raise ValidationError(
                "type phải là bug, suggestion, question hoặc other, "
                f"nhận {type!r}"
            )
        text = _nfc_strip(content)
        if not 1 <= len(text) <= MAX_CONTENT_LENGTH:
            raise ValidationError(
                "content phải từ 1 đến 5000 ký tự, "
                f"nhận {len(text)} ký tự"
            )
        page_clean = _nfc_strip(page)[:255] or None
        context_type_clean = _nfc_strip(context_type)[:50] or None
        context_id_clean = _nfc_strip(context_id)[:255] or None
        # Chống spam: đếm phản hồi của user trong 1 giờ qua — dòng
        # chưa có created_at (chưa insert) thì tính là mới gửi.
        now = datetime.now(timezone.utc)
        if user_id is not None:
            # Race tạo song song: khóa theo user trước khi đọc
            # danh sách gần đây để dedupe/trần giờ kiểm trên trạng
            # thái người thắng đã commit, không phải bản chụp cũ.
            await self._feedbacks.lock_create(user_id)
        recent = (
            await self._feedbacks.list_by_user(
                user_id, offset=0, limit=50
            )
            if user_id is not None
            else []
        )
        # Đợt 3: trùng hệt (type+content+page+context) trong 1 giờ
        # là double-click/retry/spam — trả dòng cũ, không tạo mới,
        # không tính thêm lượt. Nội dung khác vẫn gửi bình thường.
        fingerprint = _feedback_fingerprint(
            type, text, page_clean, context_type_clean,
            context_id_clean,
        )
        if user_id is not None:
            for row in recent:
                if (
                    row.type == type and row.content == text
                    and (row.page or None) == page_clean
                    and (row.context_type or None)
                    == context_type_clean
                    and (row.context_id or None) == context_id_clean
                    and (
                        row.created_at is None
                        or _as_aware(row.created_at)
                        >= now - _FEEDBACK_WINDOW
                    )
                ):
                    return row
        elif client_key:
            mono = time.monotonic()
            for key in [
                k for k, ts in _guest_recent.items()
                if mono - ts >= _GUEST_DUP_WINDOW_SECONDS
            ]:
                del _guest_recent[key]
            if (client_key, fingerprint) in _guest_recent:
                raise ValidationError(
                    "Góp ý trùng vừa gửi — chờ 2 phút rồi thử lại."
                )
            # Ghi dấu ngay trước await add: hai lượt khách song
            # song cùng client không cùng lọt qua kiểm trùng.
            _guest_recent[(client_key, fingerprint)] = mono
        sent_last_hour = sum(
            1
            for row in recent
            if row.created_at is None
            or _as_aware(row.created_at) >= now - _FEEDBACK_WINDOW
        )
        if sent_last_hour >= MAX_FEEDBACK_PER_HOUR:
            raise ValidationError(
                "Bạn gửi quá nhiều phản hồi — thử lại sau 1 giờ."
            )
        try:
            row = await self._feedbacks.add(
                Feedback(
                    user_id=user_id, type=type, content=text,
                    page=page_clean,
                    context_type=context_type_clean,
                    context_id=context_id_clean,
                )
            )
        except Exception:
            # Thêm thất bại thì gỡ dấu khách để gửi lại được ngay.
            if user_id is None and client_key:
                _guest_recent.pop((client_key, fingerprint), None)
            raise
        return row

    async def list_mine(
        self, user_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Feedback]:
        rows = await self._feedbacks.list_by_user(
            user_id, offset=offset, limit=limit
        )
        return [_mask_reply_for_sender(row) for row in rows]

    async def list_all(
        self,
        *,
        status: str | None = None,
        type: str | None = None,
        user_id: UUID | None = None,
        page: str | None = None,
        context_type: str | None = None,
        context_id: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Feedback]:
        # Chuẩn hóa khóa lọc như đường tạo (strip page/context về
        # None, status/type canonical chữ thường): thừa khoảng
        # trắng hai đầu vẫn khớp, toàn khoảng trắng = không lọc.
        # Khoảng trắng bên trong/hoa thường giữ nguyên.
        status = (status or "").strip() or None
        type = (type or "").strip() or None
        page = _nfc_strip(page) or None
        context_type = _nfc_strip(context_type) or None
        context_id = _nfc_strip(context_id) or None
        if status is not None and status not in FEEDBACK_STATUSES:
            raise ValidationError(
                "status phải là new, in_progress, resolved hoặc "
                f"closed, nhận {status!r}"
            )
        if type is not None and type not in FEEDBACK_TYPES:
            raise ValidationError(
                "type phải là bug, suggestion, question hoặc other, "
                f"nhận {type!r}"
            )
        return await self._feedbacks.list_filtered(
            status=status,
            type=type,
            user_id=user_id,
            page=page,
            context_type=context_type,
            context_id=context_id,
            offset=offset,
            limit=limit,
        )

    async def get_feedback(
        self,
        feedback_id: UUID,
        *,
        user_id: UUID,
        is_admin: bool = False,
    ) -> Feedback:
        row = await self._feedbacks.get_by_id(feedback_id)
        if row is None:
            raise NotFoundError(f"không có phản hồi {feedback_id}")
        if not is_admin and row.user_id != user_id:
            raise ForbiddenError("phản hồi này không phải của bạn")
        return row if is_admin else _mask_reply_for_sender(row)

    @atomic
    async def update_feedback(
        self,
        feedback_id: UUID,
        *,
        status: str | None | object = _UNSET,
        admin_reply: str | None | object = _UNSET,
        is_admin: bool = False,
        actor_id: UUID | None = None,
        actor_role: str | None = None,
    ) -> Feedback:
        if not is_admin:
            raise ForbiddenError("chỉ admin mới xử lý phản hồi")
        if status is _UNSET and admin_reply is _UNSET:
            raise ValidationError(
                "phải đổi status hoặc admin_reply (ít nhất một thứ)"
            )
        if status is not _UNSET:
            # Strip như khóa lọc Admin rồi lưu canonical; None,
            # toàn khoảng trắng/hoa thường/sai thật vẫn lỗi.
            if isinstance(status, str):
                status = status.strip()
            if status is None or status not in FEEDBACK_STATUSES:
                raise ValidationError(
                    "status phải là new, in_progress, resolved hoặc "
                    f"closed, nhận {status!r}"
                )
        if admin_reply is not _UNSET and admin_reply is not None:
            if not isinstance(admin_reply, str):
                raise ValidationError("admin_reply phải là chuỗi")
            # Như content lúc tạo: cắt khoảng trắng hai đầu, toàn
            # khoảng trắng là không có trả lời (xóa trả lời như
            # admin_reply=None); bên trong giữ nguyên.
            admin_reply = _nfc_strip(admin_reply) or None
            if admin_reply is not None and (
                len(admin_reply) > MAX_CONTENT_LENGTH
            ):
                raise ValidationError(
                    "admin_reply tối đa 5000 ký tự, "
                    f"nhận {len(admin_reply)} ký tự"
                )
        # Khóa dòng như đường Manager: hai lượt PATCH song song
        # tuần tự hóa, lượt sau kiểm guard trên dòng người thắng
        # đã commit thay vì bản chụp cũ ghi đè phản hồi/trạng thái.
        row = await self._feedbacks.get_by_id(
            feedback_id, for_update=True)
        if row is None:
            raise NotFoundError(f"không có phản hồi {feedback_id}")
        # Đợt 3: PATCH /feedback/{id} là đường Manager/Admin thứ
        # hai — Manager phải qua đúng guard của Manager service
        # (trần trả lời dùng chung bộ đếm, validate link/script,
        # cửa sổ sửa 15 phút, chuyển trạng thái), không vòng qua.
        # Admin giữ quyền sửa thẳng như trước.
        if actor_role == "manager":
            from app.services.manager import (
                FEEDBACK_REPLY_PER_DAY,
                FEEDBACK_REPLY_PER_HOUR,
                FEEDBACK_TRANSITIONS,
                REPLY_EDIT_MINUTES,
                ManagerService,
                _rate_limit,
            )
            if (
                status is not _UNSET and status != row.status
                and status not in FEEDBACK_TRANSITIONS.get(
                    row.status, set()
                )
            ):
                raise ValidationError(
                    f"Không chuyển góp ý {row.status} → {status}."
                )
            if admin_reply is not _UNSET and admin_reply is not None:
                admin_reply = ManagerService._validate_reply(
                    admin_reply
                )
                if (
                    row.admin_reply
                    and getattr(row, "reply_withdrawn_at", None)
                    is None
                    and admin_reply != row.admin_reply
                ):
                    within = (
                        getattr(row, "reply_updated_at", None)
                        and _as_aware(row.reply_updated_at)
                        + timedelta(minutes=REPLY_EDIT_MINUTES)
                        > datetime.now(timezone.utc)
                    )
                    if not (
                        getattr(row, "reply_author_id", None)
                        == actor_id and within
                    ):
                        raise ConflictError(
                            "Góp ý đã có phản hồi; chỉ sửa trong "
                            "15 phút hoặc Admin sửa."
                        )
                if actor_id is not None and (
                    admin_reply != row.admin_reply
                ):
                    _rate_limit(
                        "feedback_reply", actor_id,
                        FEEDBACK_REPLY_PER_HOUR,
                        FEEDBACK_REPLY_PER_DAY,
                    )
        if status is not _UNSET:
            row.status = status  # type: ignore[assignment]
        if admin_reply is not _UNSET:
            row.admin_reply = admin_reply
            # Khách anonymous: phản hồi chỉ lưu nội bộ; đã đăng
            # nhập mới hiện trong mục góp ý của người gửi.
            row.reply_visibility = (
                None if admin_reply is None
                else "internal" if row.user_id is None else "sender"
            )
            row.reply_updated_at = datetime.now(timezone.utc)
            row.reply_withdrawn_at = None
        # Đóng dấu bằng giờ Python (như WordService đóng dấu
        # edited_at): nếu để onupdate ở model tự đổi, SQLAlchemy
        # expire updated_at sau flush và FastAPI serialize response
        # phải lazy-load ngoài async context → 500 MissingGreenlet.
        row.updated_at = datetime.now(timezone.utc)
        return await self._feedbacks.update(row)


def _as_aware(value: datetime) -> datetime:
    """So sánh được với now (aware): naive thì coi như UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _mask_reply_for_sender(row: Feedback) -> Feedback:
    """Người gửi chỉ thấy phản hồi visibility=sender chưa thu hồi;
    bản cũ trước V41 (visibility NULL, có user) giữ hiện như trước."""
    withdrawn = getattr(row, "reply_withdrawn_at", None) is not None
    row.reply_withdrawn = withdrawn  # type: ignore[attr-defined]
    if withdrawn or getattr(row, "reply_visibility", None) == "internal":
        # Không sửa dòng DB: expunge khỏi session trước khi che.
        from sqlalchemy.orm import object_session
        session = object_session(row)
        if session is not None:
            session.expunge(row)
        row.admin_reply = None
    return row
