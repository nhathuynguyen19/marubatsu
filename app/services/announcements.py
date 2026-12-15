"""Chuông thông báo — service (V42, Chủ tịch code ngay 21:07 15/12).

Manager chỉ soạn/sửa nháp của mình + xem trước + gửi chờ duyệt;
Admin duyệt đăng/đăng thẳng/ẩn/khôi phục/bỏ/sửa sau đăng. Khách
đã đọc localStorage phía client; đăng nhập announcement_reads DB,
gộp union local khi đăng nhập. Text thuần (UI textContent), CTA
chỉ nội bộ allowlist, chặn Cf/bidi, NFC. Audit quản trị cùng
transaction, không email.
"""

from __future__ import annotations

import base64
import hashlib
import json
import time
import unicodedata
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.announcement import Announcement, AnnouncementRead
from app.models.users import User
from app.services.audit import add_audit_in_tx
from app.services.common import has_format_chars
from app.services.errors import (
    ConflictError, ForbiddenError, NotFoundError,
    RateLimitedError, ValidationError,
)

CATEGORIES = ("feature", "fix", "version")
# Route nội bộ được phép làm CTA (khớp ROUTES frontend).
CTA_ALLOWLIST = frozenset({
    "/", "/study", "/lookup", "/grammar", "/kanji", "/ranking",
    "/profile", "/add-words", "/alphabet", "/chatbot", "/admin",
    "/gioi-thieu", "/login", "/register",
})
_LIMITS = {"title": 120, "summary": 280, "body": 4000,
           "version_label": 60, "cta_path": 300, "deploy_ref": 120}

# Rate-limit ghi quản trị theo user (public đã có slowapi 50/phút/IP).
_write_buckets: dict[str, deque] = defaultdict(deque)
WRITE_LIMIT, WRITE_WINDOW = 60, 3600


def _check_write_rate(user_id) -> None:
    now = time.monotonic()
    bucket = _write_buckets[str(user_id)]
    while bucket and bucket[0] < now - WRITE_WINDOW:
        bucket.popleft()
    if len(bucket) >= WRITE_LIMIT:
        raise RateLimitedError(
            "Thao tác thông báo quá nhanh — thử lại sau.")
    bucket.append(now)


def _clean_text(value, field, *, required=False, multiline=False):
    if value is None:
        if required:
            raise ValidationError(f"Thiếu {field}.",
                                  reason="announcement_invalid")
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field} phải là văn bản.",
                              reason="announcement_invalid")
    if has_format_chars(value):
        raise ValidationError(
            f"{field} chứa ký tự định dạng vô hình/bidi.",
            reason="announcement_format_chars")
    text = unicodedata.normalize("NFC", value).strip()
    if not multiline:
        text = " ".join(text.split())
    if required and not text:
        raise ValidationError(f"{field} không được trống.",
                              reason="announcement_invalid")
    if len(text) > _LIMITS[field]:
        raise ValidationError(
            f"{field} tối đa {_LIMITS[field]} ký tự.",
            reason="announcement_invalid")
    for ch in text:
        if unicodedata.category(ch) == "Cc" and ch not in "\n\t":
            raise ValidationError(
                f"{field} chứa ký tự điều khiển.",
                reason="announcement_invalid")
    return text or None


def clean_announcement_fields(data: dict, *, partial=False,
                              source="manual") -> dict:
    """Chuẩn hóa + kiểm tra trường thông báo (dùng chung tạo/sửa)."""
    out: dict = {}
    if not partial or "category" in data:
        category = (data.get("category") or "").strip()
        if category not in CATEGORIES:
            raise ValidationError("Loại thông báo không hợp lệ.",
                                  reason="announcement_invalid")
        out["category"] = category
    for field, required, multiline in (
            ("title", True, False), ("summary", False, False),
            ("body", True, True), ("version_label", False, False)):
        if not partial or field in data:
            out[field] = _clean_text(
                data.get(field), field,
                required=required and not partial,
                multiline=multiline)
            if partial and field in ("title", "body") \
                    and out[field] is None:
                raise ValidationError(f"{field} không được trống.",
                                      reason="announcement_invalid")
    if not partial or "cta_path" in data:
        cta = _clean_text(data.get("cta_path"), "cta_path")
        if cta is not None:
            path = cta.split("?", 1)[0].split("#", 1)[0]
            if (not cta.startswith("/") or cta.startswith("//")
                    or "\\" in cta or "://" in cta
                    or path not in CTA_ALLOWLIST):
                raise ValidationError(
                    "Đường dẫn nút bấm chỉ được là trang nội bộ.",
                    reason="announcement_invalid")
        out["cta_path"] = cta
    category = out.get("category", data.get("category"))
    version = out.get("version_label", data.get("version_label"))
    if not partial and (category == "version" or source == "deploy") \
            and not version:
        raise ValidationError(
            "Thông báo phiên bản/deploy cần nhãn phiên bản.",
            reason="announcement_invalid")
    return out


def _now() -> datetime:
    return datetime.now(timezone.utc)


def public_out(row: Announcement, *, is_read=None) -> dict:
    out = {
        "id": str(row.id), "category": row.category,
        "title": row.title, "summary": row.summary,
        "body": row.body, "version_label": row.version_label,
        "cta_path": row.cta_path,
        "published_at": row.published_at.isoformat()
        if row.published_at else None,
        "revision": row.revision,
    }
    if is_read is not None:
        out["is_read"] = bool(is_read)
    return out


def admin_out(row: Announcement, creator_name=None) -> dict:
    out = public_out(row)
    out.update({
        "status": row.status, "source": row.source,
        "deploy_ref": row.deploy_ref,
        "creator_name": creator_name,
        "submitted_at": row.submitted_at.isoformat()
        if row.submitted_at else None,
        "hidden_at": row.hidden_at.isoformat()
        if row.hidden_at else None,
        "created_at": row.created_at.isoformat()
        if row.created_at else None,
        "updated_at": row.updated_at.isoformat()
        if row.updated_at else None,
    })
    return out


def _encode_cursor(at: datetime, row_id) -> str:
    raw = json.dumps([at.isoformat(), str(row_id)]).encode()
    return base64.urlsafe_b64encode(raw).decode()


def _decode_cursor(cursor: str | None):
    if not cursor:
        return None
    try:
        at_raw, row_id = json.loads(
            base64.urlsafe_b64decode(cursor.encode()))
        return datetime.fromisoformat(at_raw), uuid.UUID(row_id)
    except Exception:
        raise ValidationError("Cursor phân trang không hợp lệ.",
                              reason="announcement_invalid")


class AnnouncementService:
    def __init__(self, session: AsyncSession):
        self.session = session

    # -- public ---------------------------------------------------
    async def _published_query(self, user_id=None):
        stmt = select(Announcement).where(
            Announcement.status == "published")
        return stmt

    async def list_public(self, *, user_id=None, limit=20,
                          cursor=None) -> dict:
        limit = max(1, min(int(limit or 20), 50))
        stmt = select(Announcement).where(
            Announcement.status == "published")
        decoded = _decode_cursor(cursor)
        if decoded:
            at, row_id = decoded
            stmt = stmt.where(
                (Announcement.published_at < at)
                | ((Announcement.published_at == at)
                   & (Announcement.id < row_id)))
        rows = (await self.session.scalars(
            stmt.order_by(Announcement.published_at.desc(),
                          Announcement.id.desc()).limit(limit + 1)
        )).all()
        page, has_more = rows[:limit], len(rows) > limit
        read_ids = set()
        if user_id is not None and page:
            read_ids = set((await self.session.scalars(
                select(AnnouncementRead.announcement_id).where(
                    AnnouncementRead.user_id == user_id,
                    AnnouncementRead.announcement_id.in_(
                        [r.id for r in page])))).all())
        items = [public_out(
            r, is_read=(r.id in read_ids) if user_id else None)
            for r in page]
        result = {
            "items": items,
            "next_cursor": _encode_cursor(
                page[-1].published_at, page[-1].id)
            if has_more and page else None,
        }
        result.update(await self.unread(user_id=user_id))
        result["etag"] = await self.etag(
            user_id=user_id,
            unread_count=result.get("unread_count", ""))
        return result

    async def unread(self, *, user_id=None) -> dict:
        total = await self.session.scalar(
            select(func.count()).select_from(Announcement).where(
                Announcement.status == "published"))
        if user_id is None:
            ids = (await self.session.scalars(
                select(Announcement.id).where(
                    Announcement.status == "published")
                .order_by(Announcement.published_at.desc(),
                          Announcement.id.desc()).limit(200))).all()
            return {"total_published": int(total or 0),
                    "published_ids": [str(i) for i in ids]}
        read_count = await self.session.scalar(
            select(func.count()).select_from(AnnouncementRead)
            .join(Announcement,
                  Announcement.id
                  == AnnouncementRead.announcement_id)
            .where(AnnouncementRead.user_id == user_id,
                   Announcement.status == "published"))
        return {"unread_count": int(total or 0) - int(read_count or 0),
                "total_published": int(total or 0)}

    async def etag(self, *, user_id=None, unread_count=None) -> str:
        row = (await self.session.execute(
            select(func.count(), func.max(Announcement.updated_at),
                   func.max(Announcement.revision),
                   func.max(Announcement.published_at))
            .where(Announcement.status == "published"))).one()
        unread = unread_count if unread_count is not None else (
            await self.unread(user_id=user_id)).get(
            "unread_count", "")
        raw = f"{row[0]}|{row[1]}|{row[2]}|{row[3]}|{unread}"
        return '"' + hashlib.sha256(raw.encode()).hexdigest()[:32] + '"'

    async def mark_read(self, *, user_id, announcement_id) -> dict:
        row = await self.session.get(Announcement, announcement_id)
        if row is None or row.status != "published":
            raise NotFoundError("Không tìm thấy thông báo.")
        await self.session.execute(
            pg_insert(AnnouncementRead).values(
                user_id=user_id, announcement_id=announcement_id)
            .on_conflict_do_nothing())
        await self.session.commit()
        return await self.unread(user_id=user_id)

    async def merge_reads(self, *, user_id, ids) -> dict:
        clean = []
        for raw in (ids or [])[:200]:
            try:
                clean.append(uuid.UUID(str(raw)))
            except (ValueError, TypeError):
                continue
        clean = list(dict.fromkeys(clean))
        if clean:
            published = (await self.session.scalars(
                select(Announcement.id).where(
                    Announcement.id.in_(clean),
                    Announcement.status == "published"))).all()
            for ann_id in published:
                await self.session.execute(
                    pg_insert(AnnouncementRead).values(
                        user_id=user_id, announcement_id=ann_id)
                    .on_conflict_do_nothing())
            await self.session.commit()
        return await self.unread(user_id=user_id)

    async def read_all(self, *, user_id) -> dict:
        current = await self.unread(user_id=user_id)
        if current.get("unread_count", 0) <= 0:
            return current
        mark = _now()
        ids = (await self.session.scalars(
            select(Announcement.id).where(
                Announcement.status == "published",
                Announcement.published_at <= mark))).all()
        for ann_id in ids:
            await self.session.execute(
                pg_insert(AnnouncementRead).values(
                    user_id=user_id, announcement_id=ann_id)
                .on_conflict_do_nothing())
        await self.session.commit()
        return await self.unread(user_id=user_id)

    # -- quản trị --------------------------------------------------
    def _audit(self, actor, action, row, summary, ip=None):
        add_audit_in_tx(
            self.session, actor_id=actor.id, action=action,
            target_type="announcement", target_id=row.id,
            summary={"role": actor.role, "status": row.status,
                     "revision": row.revision, **summary}, ip=ip)

    async def _get(self, announcement_id, *,
                   for_update: bool = False) -> Announcement:
        if for_update:
            # Đường ghi (sửa/gửi/chuyển trạng thái) khóa dòng:
            # hai Admin/bấm đúp song song tuần tự hóa tại đây, lượt
            # sau kiểm trạng thái/revision trên dòng người thắng đã
            # commit thay vì bản chụp cũ (cùng lớp race #943-#959:
            # đăng hai lần audit hai lần, revision nhảy 2; sửa cùng
            # revision ghi đè mất lượt trước).
            row = await self.session.get(
                Announcement, announcement_id, with_for_update=True)
        else:
            row = await self.session.get(
                Announcement, announcement_id)
        if row is None:
            raise NotFoundError("Không tìm thấy thông báo.")
        return row

    async def _creator_name(self, row) -> str | None:
        if row.created_by is None:
            return None
        user = await self.session.get(User, row.created_by)
        return user.name if user else None

    async def list_admin(self, *, actor, status=None, source=None,
                         limit=50, cursor=None) -> dict:
        limit = max(1, min(int(limit or 50), 50))
        stmt = select(Announcement)
        if actor.role != "admin":
            stmt = stmt.where(Announcement.created_by == actor.id)
        if status:
            stmt = stmt.where(Announcement.status == status)
        if source:
            stmt = stmt.where(Announcement.source == source)
        decoded = _decode_cursor(cursor)
        if decoded:
            at, row_id = decoded
            stmt = stmt.where(
                (Announcement.created_at < at)
                | ((Announcement.created_at == at)
                   & (Announcement.id < row_id)))
        rows = (await self.session.scalars(
            stmt.order_by(Announcement.created_at.desc(),
                          Announcement.id.desc()).limit(limit + 1)
        )).all()
        page, has_more = rows[:limit], len(rows) > limit
        items = []
        for row in page:
            items.append(admin_out(
                row, await self._creator_name(row)))
        return {"items": items,
                "next_cursor": _encode_cursor(
                    page[-1].created_at, page[-1].id)
                if has_more and page else None}

    async def create(self, *, actor, data, publish_now=False,
                     source="manual", deploy_ref=None, ip=None,
                     _rate_checked=False):
        if not _rate_checked:
            _check_write_rate(actor.id)
        if publish_now and actor.role != "admin":
            raise ForbiddenError(
                "Manager chỉ soạn nháp, Admin duyệt đăng.")
        fields = clean_announcement_fields(data, source=source)
        row = Announcement(
            **fields, source=source, deploy_ref=deploy_ref,
            created_by=actor.id, status="draft")
        if publish_now:
            row.status = "published"
            row.published_at = _now()
            row.published_by = actor.id
        self.session.add(row)
        await self.session.flush()
        self._audit(actor, "announcement.create", row,
                    {"source": source, "publish_now": publish_now,
                     "title": row.title}, ip)
        if publish_now:
            self._audit(actor, "announcement.publish", row,
                        {"direct": True}, ip)
        await self.session.commit()
        return admin_out(row, actor.name)

    async def create_deploy_draft(self, *, actor, data, ip=None):
        deploy_ref = _clean_text(
            data.get("deploy_ref"), "deploy_ref", required=True)
        existing = await self.session.scalar(
            select(Announcement).where(
                Announcement.deploy_ref == deploy_ref))
        if existing is not None:
            # Idempotent theo deploy_ref: retry không tính lượt ghi.
            return admin_out(
                existing, await self._creator_name(existing))
        _check_write_rate(actor.id)
        try:
            return await self.create(
                actor=actor, data=data, source="deploy",
                deploy_ref=deploy_ref, ip=ip, _rate_checked=True)
        except IntegrityError:
            # Race hai lượt deploy/retry cùng deploy_ref: cả hai
            # qua kiểm idempotent ở trên, insert thua race chạm
            # unique uq_announcements_deploy_ref. Người thắng đã
            # commit mới gây được lỗi unique, nên rollback rồi tra
            # lại: có dòng người thắng thì trả idempotent như
            # đường kiểm trước (không commit/audit/tính lượt ghi
            # thêm); không có thì ném lỗi gốc, không đoán.
            await self.session.rollback()
            existing = await self.session.scalar(
                select(Announcement).where(
                    Announcement.deploy_ref == deploy_ref))
            if existing is None:
                raise
            return admin_out(
                existing, await self._creator_name(existing))

    async def preview(self, *, actor, announcement_id):
        row = await self._get(announcement_id)
        if actor.role != "admin" and row.created_by != actor.id:
            raise ForbiddenError("Chỉ xem trước nháp của mình.")
        return admin_out(row, await self._creator_name(row))

    async def update(self, *, actor, announcement_id, data, ip=None):
        _check_write_rate(actor.id)
        row = await self._get(announcement_id, for_update=True)
        if row.status == "discarded":
            raise ConflictError("Nháp đã bỏ, không sửa được.")
        if actor.role != "admin":
            if row.created_by != actor.id or row.status != "draft":
                raise ForbiddenError(
                    "Manager chỉ sửa nháp của mình.")
        revision = data.get("revision")
        if revision is not None and int(revision) != row.revision:
            raise ConflictError(
                "Thông báo đã đổi ở nơi khác — tải lại rồi sửa.")
        fields = clean_announcement_fields(data, partial=True)
        # Kiểm version_label sau khi hợp nhất.
        category = fields.get("category", row.category)
        version = fields.get("version_label", row.version_label)
        if (category == "version" or row.source == "deploy") \
                and not version:
            raise ValidationError(
                "Thông báo phiên bản/deploy cần nhãn phiên bản.",
                reason="announcement_invalid")
        diff = {}
        for key, value in fields.items():
            if getattr(row, key) != value:
                diff[key] = {"from": getattr(row, key), "to": value}
        mark_unread = bool(data.get("mark_unread_again")) \
            and actor.role == "admin" and row.status == "published"
        if not diff and not mark_unread:
            # Audit đợt 6: sửa không đổi là no-op — không tăng
            # revision/etag, không audit.
            return admin_out(row, await self._creator_name(row))
        for key, change in diff.items():
            setattr(row, key, change["to"])
        row.revision += 1
        row.updated_at = _now()
        removed = 0
        if mark_unread:
            result = await self.session.execute(
                delete(AnnouncementRead).where(
                    AnnouncementRead.announcement_id == row.id))
            removed = result.rowcount or 0
        self._audit(actor, "announcement.update", row,
                    {"diff": diff, "mark_unread_again": mark_unread,
                     "reads_removed": removed}, ip)
        await self.session.commit()
        return admin_out(row, await self._creator_name(row))

    async def submit(self, *, actor, announcement_id, ip=None):
        _check_write_rate(actor.id)
        row = await self._get(announcement_id, for_update=True)
        if actor.role != "admin" and (
                row.created_by != actor.id or row.status != "draft"):
            raise ForbiddenError("Chỉ gửi nháp của mình.")
        if row.status != "draft":
            raise ConflictError("Chỉ nháp mới gửi chờ duyệt được.")
        row.submitted_at = _now()
        row.revision += 1
        row.updated_at = _now()
        self._audit(actor, "announcement.submit", row, {}, ip)
        await self.session.commit()
        return admin_out(row, await self._creator_name(row))

    async def transition(self, *, actor, announcement_id, action,
                         reason=None, ip=None):
        _check_write_rate(actor.id)
        if actor.role != "admin":
            raise ForbiddenError(
                "Chỉ Admin duyệt đăng/ẩn/khôi phục/bỏ thông báo.")
        row = await self._get(announcement_id, for_update=True)
        reason_clean = _clean_text(reason, "summary") \
            if reason else None
        creator_revoked = False
        if row.created_by is not None:
            creator = await self.session.get(User, row.created_by)
            creator_revoked = creator is None or creator.role == "user"
        if action == "publish":
            if row.status not in ("draft", "hidden"):
                raise ConflictError("Chỉ nháp/ẩn mới đăng được.")
            row.status = "published"
            row.published_at = _now()
            row.published_by = actor.id
            row.hidden_at = None
        elif action == "hide":
            if not reason_clean:
                raise ValidationError("Ẩn thông báo cần lý do.",
                                      reason="announcement_invalid")
            if row.status != "published":
                raise ConflictError("Chỉ thông báo đã đăng mới ẩn được.")
            row.status = "hidden"
            row.hidden_at = _now()
        elif action == "restore":
            if row.status != "hidden":
                raise ConflictError("Chỉ thông báo đang ẩn mới khôi phục.")
            row.status = "published"
            row.hidden_at = None
        elif action == "discard":
            if not reason_clean:
                raise ValidationError("Bỏ nháp cần lý do.",
                                      reason="announcement_invalid")
            if row.status != "draft":
                raise ConflictError("Chỉ nháp mới bỏ được.")
            row.status = "discarded"
            row.discarded_at = _now()
        else:  # pragma: no cover
            raise ValidationError("Thao tác không hợp lệ.",
                                  reason="announcement_invalid")
        row.revision += 1
        row.updated_at = _now()
        self._audit(actor, f"announcement.{action}", row,
                    {"reason": reason_clean,
                     "creator_revoked": creator_revoked}, ip)
        await self.session.commit()
        return admin_out(row, await self._creator_name(row))
