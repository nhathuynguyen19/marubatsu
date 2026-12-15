"""Service Manager: nháp duyệt từng mục, góp ý, cấp/thu hồi role.

Mặc định an toàn phần chưa chốt (packet mục 9.2, ghi rõ):
- Nháp chờ quá 30 ngày hết hạn theo mục.
- Góp ý: Manager đổi trạng thái theo luồng
  new→in_progress→resolved→closed, mở lại kèm lý do; trả lời
  tối đa 5.000 ký tự, 30/giờ + 100/ngày, sửa trong 15 phút,
  link https chỉ domain Marubatsu, không đính kèm.
- Cấp/thu hồi Manager: 10/giờ + 30/ngày theo Admin.
- Audit danh sách/tìm kiếm tổng hợp (số dòng + bộ lọc đã che),
  đọc chi tiết ghi từng lần.
"""

from __future__ import annotations

import re
import time
import unicodedata
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from uuid import UUID
from urllib.parse import urlparse

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    ContentDraft,
    ContentDraftItem,
    Feedback,
    ManagerNotification,
    User,
)
from app.permissions import has_permission
from app.services import user_cache
from app.services.audit import add_audit_in_tx
from app.services.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    ValidationError,
)
from app.services.manager_content import (
    ManagerContentService,
    clean_payload,
    diff_snapshot,
    is_sensitive,
    snapshot_hash,
)
from app.services.manager_security import (
    admin_ids,
    notify,
    revoke_management_access,
)
from app.services.common import has_format_chars

MAX_ITEMS_PER_DRAFT = 50
DRAFT_EXPIRY_DAYS = 30
FEEDBACK_REPLY_MAX = 5000
FEEDBACK_REPLY_PER_HOUR = 30
FEEDBACK_REPLY_PER_DAY = 100
ROLE_CHANGE_PER_HOUR = 10
ROLE_CHANGE_PER_DAY = 30
DRAFT_SUBMIT_PER_HOUR = 60
# Audit đợt 6: tạo/sửa nháp (mỗi nháp tới 50 mục) cùng trần ghi
# như submit; không giới hạn tổng nháp chờ theo chốt Chủ tịch.
DRAFT_WRITE_PER_HOUR = 60
REPLY_EDIT_MINUTES = 15
ALLOWED_LINK_HOSTS = {
    "marubatsu.koyeb.app",
    "coloured-layne-nhathuynguyen-3633355c.cloud.mistral.run",
}
FEEDBACK_TRANSITIONS = {
    "new": {"in_progress", "resolved", "closed"},
    "in_progress": {"resolved", "closed", "new"},
    "resolved": {"closed", "in_progress"},
    "closed": {"in_progress"},
}

_rate: dict[tuple, list[float]] = defaultdict(list)


def _rate_limit(kind: str, user_id: UUID, per_hour: int,
                per_day: int | None = None) -> None:
    now = time.time()
    hits = [t for t in _rate[(kind, user_id)] if now - t < 86400]
    if len([t for t in hits if now - t < 3600]) >= per_hour or (
        per_day and len(hits) >= per_day
    ):
        _rate[(kind, user_id)] = hits
        raise RateLimitedError("Thao tác quá nhanh — thử lại sau.")
    hits.append(now)
    _rate[(kind, user_id)] = hits


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value):
    if value is None:
        return None
    return value if value.tzinfo else value.replace(
        tzinfo=timezone.utc
    )


def display_name(user: User | None) -> str:
    if user is None:
        return "Manager ẩn danh"
    return user.name or user.username or f"Manager #{str(user.id)[:4]}"


class ManagerService:
    def __init__(self, session: AsyncSession, *, content: ManagerContentService):
        self.session = session
        self.content = content

    # -- nháp ------------------------------------------------------------
    async def _validate_items(self, items: list[dict]) -> list[dict]:
        if not items:
            raise ValidationError("Nháp cần ít nhất một mục.")
        if len(items) > MAX_ITEMS_PER_DRAFT:
            raise ValidationError(
                f"Một nháp tối đa {MAX_ITEMS_PER_DRAFT} mục."
            )
        seen_targets = set()
        seen_create_keys = set()
        prepared = []
        for index, raw in enumerate(items):
            if not isinstance(raw, dict):
                raise ValidationError("Mục nháp phải là object.")
            content_type = raw.get("content_type")
            operation = raw.get("operation")
            target_id = raw.get("target_id")
            payload = clean_payload(
                content_type, operation, raw.get("payload") or {}
            )
            if operation == "create":
                if target_id:
                    raise ValidationError(
                        "Mục tạo mới không có target_id."
                    )
                key = (
                    content_type,
                    payload.get("written_form")
                    or payload.get("character")
                    or payload.get("slug")
                    or payload.get("title"),
                )
                if key[1] and key in seen_create_keys:
                    raise ValidationError(
                        "Hai mục tạo mới trùng khóa trong cùng nháp."
                    )
                seen_create_keys.add(key)
                base = None
            else:
                if not target_id:
                    raise ValidationError("Mục sửa/xóa cần target_id.")
                target_key = (content_type, str(target_id))
                if target_key in seen_targets:
                    raise ValidationError(
                        "Hai mục cùng nhắm một bản ghi — gộp thành một."
                    )
                seen_targets.add(target_key)
                base = await self.content.snapshot(
                    content_type, str(target_id)
                )
                if operation == "update" and not payload:
                    raise ValidationError("Mục sửa cần ít nhất một trường.")
            depends = raw.get("depends_on_item_index")
            if depends is not None:
                if (
                    not isinstance(depends, int)
                    or depends < 0 or depends >= len(items)
                    or depends == index
                ):
                    raise ValidationError("Phụ thuộc mục nháp không hợp lệ.")
            prepared.append({
                "content_type": content_type, "operation": operation,
                "target_id": str(target_id) if target_id else None,
                "payload": payload, "base": base,
                "depends_index": depends,
            })
        # Chu trình phụ thuộc.
        for start in range(len(prepared)):
            seen, cursor = set(), start
            while prepared[cursor]["depends_index"] is not None:
                cursor = prepared[cursor]["depends_index"]
                if cursor in seen:
                    raise ValidationError("Phụ thuộc mục nháp bị vòng.")
                seen.add(cursor)
        return prepared

    async def _insert_items(self, draft: ContentDraft,
                            prepared: list[dict],
                            start_position: int = 0) -> None:
        rows = []
        for offset, item in enumerate(prepared):
            row = ContentDraftItem(
                draft_id=draft.id,
                position=start_position + offset,
                content_type=item["content_type"],
                operation=item["operation"],
                target_id=item["target_id"],
                payload=item["payload"], status="draft",
                base_hash=snapshot_hash(item["base"]),
                base_snapshot=item["base"],
            )
            self.session.add(row)
            rows.append(row)
        await self.session.flush()
        for row, item in zip(rows, prepared):
            if item["depends_index"] is not None:
                row.depends_on_item_id = rows[item["depends_index"]].id
        await self.session.flush()

    @staticmethod
    def _clean_title(title: str) -> str:
        title = unicodedata.normalize(
            "NFC", (title or "").strip()
        )
        if not title or len(title) > 200 or has_format_chars(title):
            raise ValidationError("Tiêu đề nháp không hợp lệ.")
        return title

    async def create_draft(self, owner: User, title: str,
                           items: list[dict]) -> ContentDraft:
        _rate_limit("draft_write", owner.id, DRAFT_WRITE_PER_HOUR)
        prepared = await self._validate_items(items)
        draft = ContentDraft(
            owner_id=owner.id, title=self._clean_title(title)
        )
        self.session.add(draft)
        await self.session.flush()
        await self._insert_items(draft, prepared)
        add_audit_in_tx(
            self.session, actor_id=owner.id,
            action="manager.draft.created",
            target_type="content_draft", target_id=draft.id,
            summary={"title": draft.title, "items": len(prepared)},
        )
        await self.session.commit()
        return await self.get_draft(owner, draft.id, audit_read=False)

    async def _load_draft(self, draft_id: UUID) -> ContentDraft:
        draft = await self.session.scalar(
            select(ContentDraft)
            .where(ContentDraft.id == draft_id)
            .options(
                selectinload(ContentDraft.items),
                selectinload(ContentDraft.owner),
            )
        )
        if draft is None:
            raise NotFoundError("Không có nháp này.")
        return draft

    async def _lock_items(self, draft: ContentDraft) -> None:
        """Khóa dòng mọi mục nháp trước khi chủ nháp ghi trạng thái.

        Cùng lớp race chuông #961: ``_load_draft`` đọc không khóa
        nên submit/withdraw/cancel/update kiểm trạng thái trên bản
        chụp cũ — thua race hủy/duyệt vẫn ghi đè trạng thái người
        thắng (hồi sinh mục cancelled, kéo mục approved_applied về
        draft để áp dụng lại). Khóa FOR UPDATE theo thứ tự id
        (cùng khóa dòng mục ``review_item`` dùng) tuần tự hóa các
        lượt ghi; ``populate_existing`` nạp trạng thái người thắng
        đã commit vào object trong session trước khi kiểm lại.
        Tập mục lệch bản chụp (lượt sửa song song thêm/xóa mục)
        thì Conflict để tải lại, không đoán trạng thái.
        """
        locked = (await self.session.scalars(
            select(ContentDraftItem)
            .where(ContentDraftItem.draft_id == draft.id)
            .order_by(ContentDraftItem.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )).all()
        by_id = {item.id: item for item in locked}
        if set(by_id) != {item.id for item in draft.items}:
            raise ConflictError(
                "Nháp vừa được sửa ở lượt khác — tải lại rồi thử lại."
            )
        self._sync_locked_items(draft, by_id)

    @staticmethod
    def _sync_locked_items(draft: ContentDraft, by_id: dict) -> None:
        for item in draft.items:
            winner = by_id.get(item.id)
            if winner is None or winner is item:
                continue
            for field in (
                "position", "content_type", "operation", "target_id",
                "payload", "status", "base_hash", "base_snapshot",
                "depends_on_item_id", "review_reason",
                "reviewed_by_id", "reviewed_at", "applied_target_id",
                "version", "updated_at",
            ):
                setattr(item, field, getattr(winner, field))

    async def _lock_candidate_items(
            self, draft: ContentDraft, candidates: list) -> set:
        """Khóa dòng mục ứng viên expire/conflict khi đọc nháp.

        Đọc nháp cũng ghi trạng thái (expire/conflict) nên phải
        khóa như đường duyệt: không khóa thì lượt đọc thấy
        ``pending_review`` cũ rồi ghi đè mục người thắng vừa
        duyệt áp dụng thành expired/conflict, hồi sinh mục đã
        áp dụng. Chỉ khóa ứng viên theo thứ tự id (cùng thứ tự
        ``_lock_items``/``review_item``) + ``populate_existing``
        nạp trạng thái người thắng trước khi kiểm lại; mục đã
        bị lượt sửa song song xóa thì bỏ qua, không ghi lên
        dòng không còn tồn tại.
        """
        if not candidates:
            return set()
        locked = (await self.session.scalars(
            select(ContentDraftItem)
            .where(ContentDraftItem.id.in_(
                [item.id for item in candidates]))
            .order_by(ContentDraftItem.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )).all()
        by_id = {item.id: item for item in locked}
        self._sync_locked_items(draft, by_id)
        return set(by_id)

    async def _expire_stale(self, draft: ContentDraft) -> None:
        cutoff = _now() - timedelta(days=DRAFT_EXPIRY_DAYS)
        candidates = [
            item for item in draft.items
            if item.status == "pending_review"
            and _aware(item.updated_at) < cutoff
        ]
        locked_ids = await self._lock_candidate_items(
            draft, candidates)
        changed = False
        for item in candidates:
            if item.id not in locked_ids:
                continue
            if item.status == "pending_review" and _aware(
                item.updated_at
            ) < cutoff:
                item.status = "expired"
                item.review_reason = "Nháp chờ quá 30 ngày."
                changed = True
        if changed:
            add_audit_in_tx(
                self.session, actor_id=None,
                action="manager.draft.expired",
                target_type="content_draft", target_id=draft.id,
                summary={},
            )
            await notify(
                self.session, [draft.owner_id],
                kind="manager.draft.expired",
                title="Nháp chờ duyệt đã hết hạn",
                target_type="content_draft", target_id=draft.id,
            )
            await self.session.commit()

    async def _refresh_conflicts(self, draft: ContentDraft,
                                 viewer: User) -> None:
        """Mục pending mà nền đã đổi -> conflict ngay khi đọc nháp.

        Admin sửa thẳng qua tab Kho cũ (PATCH /kho/words...) không
        qua direct_write nên chưa ai đánh dấu; hàng đợi duyệt phải
        hiện conflict trước khi Admin bấm duyệt, không chỉ chặn ở
        hash-check lúc approve (QA tích hợp thật 15/12/2026)."""
        candidates = [
            item for item in draft.items
            if item.status == "pending_review"
            and item.operation != "create"
        ]
        locked_ids = await self._lock_candidate_items(
            draft, candidates)
        changed = []
        for item in candidates:
            if item.id not in locked_ids:
                continue
            if item.status != "pending_review" or item.operation == "create":
                continue
            try:
                current = await self.content.snapshot(
                    item.content_type, item.target_id
                )
                stale = snapshot_hash(current) != item.base_hash
            except (NotFoundError, ValidationError):
                stale = True
            if stale:
                item.status = "conflict"
                item.review_reason = "Dữ liệu gốc đã đổi từ lúc tạo nháp."
                item.version += 1
                changed.append(item)
        if not changed:
            return
        for item in changed:
            add_audit_in_tx(
                self.session, actor_id=viewer.id,
                action="manager.draft.item_conflict",
                target_type="content_draft_item", target_id=item.id,
                summary={"draft_id": str(draft.id)},
            )
        await notify(
            self.session, [draft.owner_id],
            kind="manager.draft.conflict",
            title="Mục nháp bị xung đột dữ liệu gốc",
            target_type="content_draft", target_id=draft.id,
        )
        await self.session.commit()

    def serialize_draft(self, draft: ContentDraft,
                        viewer: User) -> dict:
        counts: dict[str, int] = defaultdict(int)
        items = []
        for item in sorted(draft.items, key=lambda x: x.position):
            counts[item.status] += 1
            items.append({
                "id": str(item.id), "position": item.position,
                "content_type": item.content_type,
                "operation": item.operation,
                "target_id": item.target_id,
                "payload": item.payload, "status": item.status,
                "base_hash": item.base_hash,
                "base_snapshot": item.base_snapshot,
                "diff": diff_snapshot(
                    item.base_snapshot, item.payload, item.operation
                ),
                "warnings": self.content.warnings(
                    item.content_type, item.operation,
                    item.base_snapshot, item.payload,
                ),
                "sensitive": is_sensitive(
                    item.content_type, item.operation, item.payload
                ),
                "depends_on_item_id": (
                    str(item.depends_on_item_id)
                    if item.depends_on_item_id else None
                ),
                "review_reason": item.review_reason,
                "applied_target_id": item.applied_target_id,
                "version": item.version,
            })
        statuses = set(counts)
        if statuses <= {"approved_applied"}:
            status = "approved_applied"
        elif "pending_review" in statuses:
            status = "pending_review"
        elif "conflict" in statuses:
            status = "conflict"
        elif "changes_requested" in statuses:
            status = "changes_requested"
        elif statuses & {"approved_applied", "rejected"} and (
            statuses <= {"approved_applied", "rejected", "cancelled",
                         "expired"}
        ):
            status = "partially_reviewed"
        elif statuses == {"cancelled"}:
            status = "cancelled"
        elif statuses == {"rejected"}:
            status = "rejected"
        elif statuses == {"expired"}:
            status = "expired"
        else:
            status = "draft"
        return {
            "id": str(draft.id), "title": draft.title,
            "owner_display_name": display_name(draft.owner),
            "is_owner": draft.owner_id == viewer.id,
            "status": status, "counts": dict(counts),
            "items": items,
            "created_at": _aware(draft.created_at),
            "updated_at": _aware(draft.updated_at),
            "submitted_at": _aware(draft.submitted_at),
        }

    async def list_drafts(self, viewer: User, *, status: str | None = None,
                          offset: int = 0, limit: int = 50) -> dict:
        rows = (await self.session.scalars(
            select(ContentDraft)
            .options(
                selectinload(ContentDraft.items),
                selectinload(ContentDraft.owner),
            )
            .order_by(ContentDraft.created_at.desc())
            .offset(max(0, offset)).limit(max(1, min(limit, 100)))
        )).all()
        out = []
        for draft in rows:
            await self._expire_stale(draft)
            data = self.serialize_draft(draft, viewer)
            if status and data["status"] != status:
                continue
            data["items"] = []
            out.append(data)
        add_audit_in_tx(
            self.session, actor_id=viewer.id,
            action="manager.draft.list_read",
            target_type="content_draft", target_id=None,
            summary={"rows": len(out), "status_filter": status},
        )
        await self.session.commit()
        return {"drafts": out}

    async def get_draft(self, viewer: User, draft_id: UUID,
                        *, audit_read: bool = True) -> dict:
        draft = await self._load_draft(draft_id)
        await self._expire_stale(draft)
        await self._refresh_conflicts(draft, viewer)
        if audit_read and draft.owner_id != viewer.id:
            add_audit_in_tx(
                self.session, actor_id=viewer.id,
                action="manager.draft.read_other",
                target_type="content_draft", target_id=draft.id,
                summary={"owner_display_name": display_name(draft.owner)},
            )
            await self.session.commit()
        return self.serialize_draft(draft, viewer)

    async def update_draft(self, owner: User, draft_id: UUID,
                           title: str | None,
                           items: list[dict]) -> dict:
        _rate_limit("draft_write", owner.id, DRAFT_WRITE_PER_HOUR)
        draft = await self._load_draft(draft_id)
        if draft.owner_id != owner.id:
            raise ForbiddenError("Chỉ chủ nháp mới sửa nháp của mình.")
        if any(i.status == "pending_review" for i in draft.items):
            raise ConflictError(
                "Nháp đang chờ duyệt — rút về trước khi sửa."
            )
        prepared = await self._validate_items(items)
        # Khóa dòng mục rồi kiểm lại: lượt submit song song vừa
        # thắng thì mục đã pending_review, không xóa/sửa đè được.
        await self._lock_items(draft)
        if any(i.status == "pending_review" for i in draft.items):
            raise ConflictError(
                "Nháp đang chờ duyệt — rút về trước khi sửa."
            )
        terminal = [i for i in draft.items if i.status in (
            "approved_applied", "rejected", "cancelled", "expired"
        )]
        if len(prepared) + len(terminal) > MAX_ITEMS_PER_DRAFT:
            raise ValidationError(
                f"Một nháp tối đa {MAX_ITEMS_PER_DRAFT} mục."
            )
        for item in list(draft.items):
            if item not in terminal:
                await self.session.delete(item)
        await self.session.flush()
        if title is not None:
            draft.title = self._clean_title(title)
        await self._insert_items(draft, prepared)
        for offset, item in enumerate(terminal):
            item.position = len(prepared) + offset
        draft.updated_at = _now()
        add_audit_in_tx(
            self.session, actor_id=owner.id,
            action="manager.draft.updated",
            target_type="content_draft", target_id=draft.id,
            summary={"items": len(prepared)},
        )
        await self.session.commit()
        return await self.get_draft(owner, draft_id, audit_read=False)

    async def _owner_transition(self, owner: User, draft_id: UUID,
                                action: str) -> dict:
        draft = await self._load_draft(draft_id)
        if draft.owner_id != owner.id:
            raise ForbiddenError("Chỉ chủ nháp mới thao tác nháp này.")
        await self._expire_stale(draft)
        # Khóa dòng mục (sau expire, vì expire có thể commit nhả
        # khóa) rồi mới kiểm trạng thái người thắng đã commit.
        await self._lock_items(draft)
        if action == "submit":
            editable = [i for i in draft.items if i.status in (
                "draft", "changes_requested", "conflict"
            )]
            if not editable:
                raise ValidationError("Không có mục nào để gửi duyệt.")
            _rate_limit("draft_submit", owner.id, DRAFT_SUBMIT_PER_HOUR)
            for item in editable:
                item.status = "pending_review"
                item.review_reason = None
                item.version += 1
            draft.submitted_at = _now()
            await notify(
                self.session, await admin_ids(self.session),
                kind="manager.draft.pending",
                title="Có nháp Manager chờ duyệt",
                body=draft.title, target_type="content_draft",
                target_id=draft.id,
            )
        elif action == "withdraw":
            pending = [i for i in draft.items
                       if i.status == "pending_review"]
            if not pending:
                raise ValidationError("Không có mục đang chờ duyệt.")
            for item in pending:
                item.status = "draft"
                item.version += 1
        elif action == "cancel":
            active = [i for i in draft.items if i.status in (
                "draft", "pending_review", "changes_requested",
                "conflict",
            )]
            if not active:
                raise ValidationError("Không có mục nào để hủy.")
            for item in active:
                item.status = "cancelled"
                item.version += 1
        draft.updated_at = _now()
        add_audit_in_tx(
            self.session, actor_id=owner.id,
            action=f"manager.draft.{action}",
            target_type="content_draft", target_id=draft.id,
            summary={"title": draft.title},
        )
        await self.session.commit()
        return await self.get_draft(owner, draft_id, audit_read=False)

    async def submit_draft(self, owner, draft_id):
        return await self._owner_transition(owner, draft_id, "submit")

    async def withdraw_draft(self, owner, draft_id):
        return await self._owner_transition(owner, draft_id, "withdraw")

    async def cancel_draft(self, owner, draft_id):
        return await self._owner_transition(owner, draft_id, "cancel")

    async def review_item(self, admin: User, draft_id: UUID,
                          item_id: UUID, action: str,
                          reason: str | None = None) -> dict:
        if admin.role != "admin":
            raise ForbiddenError("Chỉ Admin duyệt nháp.")
        draft = await self._load_draft(draft_id)
        await self._expire_stale(draft)
        if draft.owner_id == admin.id:
            raise ForbiddenError(
                "Không tự duyệt nháp của chính mình."
            )
        # Khóa dòng mục: hai Admin duyệt cùng lúc chỉ một thắng.
        # populate_existing nạp trạng thái/version người thắng đã
        # commit (object trong session giữ bản chụp cũ nếu không).
        locked = await self.session.scalar(
            select(ContentDraftItem)
            .where(ContentDraftItem.id == item_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        item = next((i for i in draft.items if i.id == item_id), None)
        if locked is not None and item is not None and locked is not item:
            for field in (
                "status", "version", "review_reason",
                "reviewed_by_id", "reviewed_at", "applied_target_id",
                "payload", "target_id", "updated_at",
            ):
                setattr(item, field, getattr(locked, field))
        if item is None:
            raise NotFoundError("Không có mục nháp này.")
        if item.status != "pending_review":
            raise ConflictError("Mục nháp không còn chờ duyệt.")
        if action in ("reject", "request_changes"):
            if not (reason or "").strip():
                raise ValidationError("Cần lý do khi từ chối/yêu cầu sửa.")
            item.status = (
                "rejected" if action == "reject"
                else "changes_requested"
            )
            item.review_reason = reason.strip()[:2000]
            item.reviewed_by_id = admin.id
            item.reviewed_at = _now()
            item.version += 1
            add_audit_in_tx(
                self.session, actor_id=admin.id,
                action=f"manager.draft.item_{action}",
                target_type="content_draft_item", target_id=item.id,
                summary={"draft_id": str(draft.id),
                         "reason": item.review_reason,
                         "content_type": item.content_type,
                         "operation": item.operation},
            )
            await notify(
                self.session, [draft.owner_id],
                kind=f"manager.draft.{action}",
                title="Nháp đã được Admin xử lý",
                body=item.review_reason,
                target_type="content_draft", target_id=draft.id,
            )
            await self.session.commit()
            return await self.get_draft(admin, draft_id,
                                        audit_read=False)
        if action != "approve":
            raise ValidationError("Hành động duyệt không hợp lệ.")
        if item.depends_on_item_id:
            dependency = next(
                (i for i in draft.items
                 if i.id == item.depends_on_item_id), None
            )
            if dependency is None or (
                dependency.status != "approved_applied"
            ):
                raise ConflictError(
                    "Mục phụ thuộc chưa được duyệt áp dụng."
                )
        if item.operation != "create":
            current = await self.content.snapshot(
                item.content_type, item.target_id
            )
            if snapshot_hash(current) != item.base_hash:
                item.status = "conflict"
                item.review_reason = (
                    "Dữ liệu gốc đã đổi từ lúc tạo nháp."
                )
                item.reviewed_by_id = admin.id
                item.reviewed_at = _now()
                item.version += 1
                add_audit_in_tx(
                    self.session, actor_id=admin.id,
                    action="manager.draft.item_conflict",
                    target_type="content_draft_item",
                    target_id=item.id,
                    summary={"draft_id": str(draft.id)},
                )
                await notify(
                    self.session, [draft.owner_id],
                    kind="manager.draft.conflict",
                    title="Mục nháp bị xung đột dữ liệu gốc",
                    target_type="content_draft", target_id=draft.id,
                )
                await self.session.commit()
                raise ConflictError(
                    "Dữ liệu gốc đã đổi — mục nháp chuyển conflict."
                )
        self.session.info["manager_defer_commit"] = True
        try:
            async with self.session.begin_nested():
                applied_id = await self.content.apply(
                    item.content_type, item.operation,
                    item.target_id, item.payload,
                )
                item.status = "approved_applied"
                item.applied_target_id = applied_id
                item.reviewed_by_id = admin.id
                item.reviewed_at = _now()
                item.review_reason = (reason or "").strip()[:2000] or None
                item.version += 1
                add_audit_in_tx(
                    self.session, actor_id=admin.id,
                    action="manager.draft.item_approved",
                    target_type="content_draft_item",
                    target_id=item.id,
                    summary={
                        "draft_id": str(draft.id),
                        "content_type": item.content_type,
                        "operation": item.operation,
                        "applied_target_id": applied_id,
                        "diff": diff_snapshot(
                            item.base_snapshot, item.payload,
                            item.operation,
                        ),
                    },
                )
                await notify(
                    self.session, [draft.owner_id],
                    kind="manager.draft.approved",
                    title="Một mục nháp đã được duyệt áp dụng",
                    target_type="content_draft", target_id=draft.id,
                )
                await self.session.flush()
        finally:
            self.session.info.pop("manager_defer_commit", None)
        await self.session.commit()
        return await self.get_draft(admin, draft_id, audit_read=False)

    async def direct_write(self, admin: User, content_type: str,
                           operation: str, target_id: str | None,
                           payload: dict,
                           reason: str | None = None) -> dict:
        if not has_permission(admin.role, f"content.{content_type}.write_direct"):
            raise ForbiddenError("Chỉ Admin sửa thẳng nội dung.")
        if is_sensitive(content_type, operation, payload) and not (
            reason or ""
        ).strip():
            raise ValidationError("Thao tác nhạy cảm cần lý do.")
        before = None
        if operation != "create":
            before = await self.content.snapshot(content_type, target_id)
        self.session.info["manager_defer_commit"] = True
        try:
            async with self.session.begin_nested():
                applied_id = await self.content.apply(
                    content_type, operation, target_id, payload
                )
                add_audit_in_tx(
                    self.session, actor_id=admin.id,
                    action="manager.content.direct_write",
                    target_type=content_type, target_id=applied_id,
                    summary={
                        "operation": operation,
                        "reason": (reason or "").strip()[:500],
                        "diff": diff_snapshot(before, payload, operation),
                    },
                )
                # Nháp chờ cùng bản ghi -> conflict, không ghi đè.
                if target_id:
                    pending = (await self.session.scalars(
                        select(ContentDraftItem).where(
                            ContentDraftItem.content_type == content_type,
                            ContentDraftItem.target_id == str(target_id),
                            ContentDraftItem.status.in_((
                                "pending_review", "changes_requested",
                                "conflict",
                            )),
                        )
                    )).all()
                    for item in pending:
                        item.status = "conflict"
                        item.review_reason = (
                            "Admin đã sửa thẳng bản ghi này."
                        )
                        item.version += 1
                        draft = await self.session.get(
                            ContentDraft, item.draft_id
                        )
                        if draft is not None:
                            await notify(
                                self.session, [draft.owner_id],
                                kind="manager.draft.conflict",
                                title="Nháp xung đột do Admin sửa thẳng",
                                target_type="content_draft",
                                target_id=draft.id,
                            )
                await self.session.flush()
        finally:
            self.session.info.pop("manager_defer_commit", None)
        await self.session.commit()
        snapshot = await self.content.snapshot(content_type, applied_id)
        return {"id": applied_id, "content_type": content_type,
                "snapshot": snapshot}

    # -- góp ý -------------------------------------------------------------
    @staticmethod
    def _serialize_feedback(row: Feedback,
                            sender: User | None) -> dict:
        return {
            "id": str(row.id), "type": row.type,
            "content": row.content, "status": row.status,
            "page": row.page, "context_type": row.context_type,
            "context_id": row.context_id,
            "sender_display_name": (
                display_name(sender) if sender else "Khách ẩn danh"
            ),
            "is_anonymous": row.user_id is None,
            "reply": row.admin_reply,
            "admin_reply": row.admin_reply,
            "reply_visibility": row.reply_visibility,
            "reply_withdrawn": row.reply_withdrawn_at is not None,
            "reply_updated_at": _aware(row.reply_updated_at),
            "created_at": _aware(row.created_at),
            "updated_at": _aware(row.updated_at),
        }

    async def list_feedback(self, viewer: User, *,
                            status: str | None = None,
                            offset: int = 0, limit: int = 50) -> dict:
        stmt = select(Feedback).order_by(Feedback.created_at.desc())
        if status:
            stmt = stmt.where(Feedback.status == status)
        rows = (await self.session.scalars(
            stmt.offset(max(0, offset))
            .limit(max(1, min(limit, 100)))
        )).all()
        out = []
        for row in rows:
            sender = (
                await self.session.get(User, row.user_id)
                if row.user_id else None
            )
            out.append(self._serialize_feedback(row, sender))
        add_audit_in_tx(
            self.session, actor_id=viewer.id,
            action="manager.feedback.list_read",
            target_type="feedback", target_id=None,
            summary={"rows": len(out), "status_filter": status},
        )
        await self.session.commit()
        return {"feedback": out}

    async def _load_feedback(self, feedback_id: UUID, *,
                             for_update: bool = False) -> Feedback:
        if for_update:
            # Đường ghi (trả lời/đổi trạng thái/thu hồi) khóa
            # dòng: hai Manager/bấm đúp song song tuần tự hóa tại
            # đây, lượt sau kiểm phản hồi/trạng thái trên dòng
            # người thắng đã commit thay vì bản chụp cũ (cùng lớp
            # race #943-#962: cả hai cùng trả lời ghi đè nhau +
            # audit hai lần; chuyển trạng thái ghi đè người thắng).
            row = await self.session.get(
                Feedback, feedback_id, with_for_update=True,
                populate_existing=True)
        else:
            row = await self.session.get(Feedback, feedback_id)
        if row is None:
            raise NotFoundError("Không có góp ý này.")
        return row

    async def get_feedback(self, viewer: User,
                           feedback_id: UUID) -> dict:
        row = await self._load_feedback(feedback_id)
        sender = (
            await self.session.get(User, row.user_id)
            if row.user_id else None
        )
        add_audit_in_tx(
            self.session, actor_id=viewer.id,
            action="manager.feedback.read",
            target_type="feedback", target_id=row.id,
            summary={"is_anonymous": row.user_id is None},
        )
        await self.session.commit()
        return self._serialize_feedback(row, sender)

    @staticmethod
    def _validate_reply(reply: str) -> str:
        reply = unicodedata.normalize("NFC", (reply or "").strip())
        if not reply or len(reply) > FEEDBACK_REPLY_MAX:
            raise ValidationError(
                f"Phản hồi cần 1–{FEEDBACK_REPLY_MAX} ký tự."
            )
        if has_format_chars(reply) or re.search(
            r"<\s*(script|iframe|img|a)\b|javascript\s*:",
            reply, re.IGNORECASE,
        ):
            raise ValidationError("Phản hồi chỉ nhận văn bản thuần.")
        for url in re.findall(r"https?://[^\s)]+", reply):
            parsed = urlparse(url)
            if parsed.scheme != "https" or (
                parsed.hostname not in ALLOWED_LINK_HOSTS
            ):
                raise ValidationError(
                    "Chỉ được link https tới domain Marubatsu."
                )
        return reply

    async def reply_feedback(self, actor: User, feedback_id: UUID,
                             reply: str) -> dict:
        reply = self._validate_reply(reply)
        row = await self._load_feedback(feedback_id, for_update=True)
        if row.admin_reply and row.reply_withdrawn_at is None:
            within = row.reply_updated_at and _aware(
                row.reply_updated_at
            ) + timedelta(minutes=REPLY_EDIT_MINUTES) > _now()
            if actor.role != "admin" and not (
                row.reply_author_id == actor.id and within
            ):
                raise ConflictError(
                    "Góp ý đã có phản hồi; chỉ sửa trong 15 phút "
                    "hoặc Admin sửa."
                )
        # Trần chỉ tính khi thật ghi: lượt thua race nhận
        # Conflict ở trên không bị tính lượt trả lời.
        _rate_limit(
            "feedback_reply", actor.id,
            FEEDBACK_REPLY_PER_HOUR, FEEDBACK_REPLY_PER_DAY,
        )
        row.admin_reply = reply
        row.reply_author_id = actor.id
        # Khách anonymous: chỉ lưu nội bộ, không hiện/gửi cho khách.
        row.reply_visibility = (
            "internal" if row.user_id is None else "sender"
        )
        row.reply_updated_at = _now()
        row.reply_withdrawn_at = None
        if row.status == "new":
            row.status = "in_progress"
        add_audit_in_tx(
            self.session, actor_id=actor.id,
            action="manager.feedback.replied",
            target_type="feedback", target_id=row.id,
            summary={"visibility": row.reply_visibility,
                     "is_anonymous": row.user_id is None},
        )
        await self.session.commit()
        await self.session.refresh(row)
        sender = (
            await self.session.get(User, row.user_id)
            if row.user_id else None
        )
        return self._serialize_feedback(row, sender)

    async def update_feedback_status(self, actor: User,
                                     feedback_id: UUID, status: str,
                                     reason: str | None) -> dict:
        if not (reason or "").strip():
            raise ValidationError("Đổi trạng thái góp ý cần lý do.")
        row = await self._load_feedback(feedback_id, for_update=True)
        if status != row.status and status not in (
            FEEDBACK_TRANSITIONS.get(row.status, set())
        ):
            raise ValidationError(
                f"Không chuyển góp ý {row.status} → {status}."
            )
        before = row.status
        if status == before:
            # Audit đợt 6: cùng trạng thái là no-op, không audit.
            sender = (
                await self.session.get(User, row.user_id)
                if row.user_id else None
            )
            return self._serialize_feedback(row, sender)
        row.status = status
        add_audit_in_tx(
            self.session, actor_id=actor.id,
            action="manager.feedback.status",
            target_type="feedback", target_id=row.id,
            summary={"before": before, "after": status,
                     "reason": reason.strip()[:500]},
        )
        await self.session.commit()
        await self.session.refresh(row)
        sender = (
            await self.session.get(User, row.user_id)
            if row.user_id else None
        )
        return self._serialize_feedback(row, sender)

    async def withdraw_reply(self, actor: User, feedback_id: UUID,
                             reason: str) -> dict:
        if not (reason or "").strip():
            raise ValidationError("Thu hồi phản hồi cần lý do.")
        row = await self._load_feedback(feedback_id, for_update=True)
        if not row.admin_reply or row.reply_withdrawn_at is not None:
            raise ValidationError("Không có phản hồi để thu hồi.")
        within = row.reply_updated_at and _aware(
            row.reply_updated_at
        ) + timedelta(minutes=REPLY_EDIT_MINUTES) > _now()
        if actor.role != "admin" and not (
            row.reply_author_id == actor.id and within
        ):
            raise ForbiddenError(
                "Sau cửa sổ sửa chỉ Admin thu hồi phản hồi."
            )
        row.reply_withdrawn_at = _now()
        add_audit_in_tx(
            self.session, actor_id=actor.id,
            action="manager.feedback.reply_withdrawn",
            target_type="feedback", target_id=row.id,
            summary={"reason": reason.strip()[:500]},
        )
        await self.session.commit()
        await self.session.refresh(row)
        sender = (
            await self.session.get(User, row.user_id)
            if row.user_id else None
        )
        return self._serialize_feedback(row, sender)

    # -- cấp/thu hồi Manager ------------------------------------------------
    async def change_manager_role(self, admin: User, target_id: UUID,
                                  *, grant: bool, reason: str,
                                  confirm: bool,
                                  expected_role_version: int | None,
                                  ) -> dict:
        permission = (
            "role.manager.grant" if grant else "role.manager.revoke"
        )
        if not has_permission(admin.role, permission):
            raise ForbiddenError("Chỉ Admin cấp/thu hồi Manager.")
        if not confirm:
            raise ValidationError("Cần xác nhận cấp/thu hồi Manager.")
        if not (reason or "").strip():
            raise ValidationError("Cần lý do cấp/thu hồi Manager.")
        if admin.id == target_id:
            raise ForbiddenError(
                "Không tự cấp Manager cho mình hoặc tự hạ quyền."
            )
        _rate_limit(
            "role_change", admin.id,
            ROLE_CHANGE_PER_HOUR, ROLE_CHANGE_PER_DAY,
        )
        target = await self.session.scalar(
            select(User).where(User.id == target_id)
            .with_for_update()
        )
        if target is None or target.is_deleted:
            raise NotFoundError("Không có tài khoản này.")
        if expected_role_version is not None and (
            target.role_version != expected_role_version
        ):
            raise ConflictError(
                "Role đã thay đổi bởi Admin khác — tải lại."
            )
        before = target.role
        if grant:
            if before != "user":
                raise ValidationError(
                    "Chỉ cấp Manager cho tài khoản user; không nâng "
                    "qua đường Manager."
                )
            target.role = "manager"
        else:
            if before != "manager":
                raise ValidationError(
                    "Chỉ thu hồi Manager; không hạ Admin qua luồng này."
                )
            target.role = "user"
        target.role_version += 1
        await revoke_management_access(
            self.session, target.id,
            reason="role_granted" if grant else "role_revoked",
            refresh_tokens=True,
        )
        if not grant:
            # Nháp draft/changes/conflict đóng băng; pending giữ
            # cho Admin duyệt/từ chối.
            draft_ids = list((await self.session.scalars(
                select(ContentDraft.id).where(
                    ContentDraft.owner_id == target.id
                )
            )).all())
            if draft_ids:
                await self.session.execute(
                    update(ContentDraftItem)
                    .where(
                        ContentDraftItem.draft_id.in_(draft_ids),
                        ContentDraftItem.status.in_((
                            "draft", "changes_requested", "conflict",
                        )),
                    )
                    .values(status="cancelled")
                )
        add_audit_in_tx(
            self.session, actor_id=admin.id,
            action=(
                "manager.role.granted" if grant
                else "manager.role.revoked"
            ),
            target_type="user", target_id=target.id,
            summary={
                "target_display_name": display_name(target),
                "before": before, "after": target.role,
                "reason": reason.strip()[:500],
                "role_version": target.role_version,
            },
        )
        await notify(
            self.session,
            [target.id, *await admin_ids(self.session)],
            kind="manager.role.changed",
            title=(
                "Đã cấp quyền Manager" if grant
                else "Đã thu hồi quyền Manager"
            ),
            body=f"{display_name(target)}: {before} → {target.role}",
            target_type="user", target_id=target.id,
        )
        await self.session.commit()
        user_cache.invalidate(target.id)
        return {
            "user_id": str(target.id),
            "display_name": display_name(target),
            "role": target.role,
            "role_version": target.role_version,
        }

    # -- thông báo -----------------------------------------------------------
    async def list_notifications(self, user: User) -> dict:
        rows = (await self.session.scalars(
            select(ManagerNotification)
            .where(ManagerNotification.user_id == user.id)
            .order_by(ManagerNotification.created_at.desc())
            .limit(100)
        )).all()
        return {"notifications": [{
            "id": str(r.id), "kind": r.kind, "title": r.title,
            "body": r.body, "target_type": r.target_type,
            "target_id": r.target_id,
            "read_at": _aware(r.read_at),
            "created_at": _aware(r.created_at),
        } for r in rows]}

    async def mark_notification_read(self, user: User,
                                     notification_id: UUID) -> dict:
        row = await self.session.get(ManagerNotification,
                                     notification_id)
        if row is None or row.user_id != user.id:
            raise NotFoundError("Không có thông báo này.")
        if row.read_at is None:
            row.read_at = _now()
            await self.session.commit()
        return {"id": str(row.id), "read_at": row.read_at}
