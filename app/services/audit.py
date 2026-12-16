"""Ghi audit log thao tác quản trị (Admin giai đoạn A).

Best-effort sau khi mutation đã commit: lỗi ghi log chỉ log cảnh báo,
không làm hỏng thao tác admin đã thành công. Summary lọc bỏ mọi khóa
chứa password/token/secret/hash và cắt ngắn chuỗi dài.
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_audit import AdminAuditLog

_log = logging.getLogger("app.audit")
_SECRET_KEYS = ("password", "token", "secret", "hash", "authorization")


def sanitize_summary(summary: dict | None) -> dict:
    out: dict = {}
    for key, value in (summary or {}).items():
        if any(s in str(key).lower() for s in _SECRET_KEYS):
            continue
        if isinstance(value, str):
            value = value[:200]
        elif isinstance(value, (list, tuple)):
            value = [str(v)[:100] for v in value[:20]]
        elif value is not None and not isinstance(value, (int, float, bool)):
            value = str(value)[:200]
        out[str(key)[:80]] = value
    return out


def add_audit_in_tx(session: AsyncSession, *, actor_id, action: str,
                    target_type: str, target_id=None,
                    summary: dict | None = None,
                    ip: str | None = None) -> None:
    """Audit cung transaction mutation: caller commit/rollback chung."""
    session.add(AdminAuditLog(
        actor_id=actor_id, action=action[:80],
        target_type=target_type[:50],
        target_id=str(target_id)[:255] if target_id is not None else None,
        summary=sanitize_summary(summary),
        ip=(ip or "")[:64] or None,
    ))


async def record_audit(session: AsyncSession, *, actor_id, action: str,
                       target_type: str, target_id=None,
                       summary: dict | None = None, ip: str | None = None) -> None:
    try:
        session.add(AdminAuditLog(
            actor_id=actor_id, action=action[:80], target_type=target_type[:50],
            target_id=str(target_id)[:255] if target_id is not None else None,
            summary=sanitize_summary(summary),
            ip=(ip or "")[:64] or None,
        ))
        await session.commit()
    except Exception:
        _log.exception("ghi audit log that bai action=%s", action)
        try:
            await session.rollback()
        except Exception:
            pass


async def list_audit(session: AsyncSession, *, limit: int = 50, offset: int = 0):
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    total = await session.scalar(select(func.count()).select_from(AdminAuditLog))
    rows = (await session.scalars(
        select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc())
        .limit(limit).offset(offset)
    )).all()
    return list(rows), int(total or 0)


async def list_db_audit(session: AsyncSession, *, limit: int = 50,
                        offset: int = 0, table_name: str | None = None,
                        actor_id=None, action: str | None = None,
                        row_pk: str | None = None):
    """Đọc db_audit_log (V32) — chỉ gọi sau require_admin.

    Lọc theo bảng/actor/action/khóa dòng, mới nhất trước. Việc đọc
    này là Read nhạy cảm: router ghi admin_audit_log
    action='db_audit.read' kèm bộ lọc đã dùng.
    """
    from app.models.db_audit import DbAuditLog

    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    # Trigger ghi table_name/action/row_pk canonical không khoảng
    # trắng hai đầu; lọc thừa khoảng trắng phải khớp, toàn khoảng
    # trắng coi như không lọc (như lọc feedback Admin). Khoảng
    # trắng bên trong và hoa thường giữ nguyên.
    table_name = (table_name or "").strip() or None
    action = (action or "").strip() or None
    row_pk = (row_pk or "").strip() or None
    stmt = select(DbAuditLog)
    count_stmt = select(func.count()).select_from(DbAuditLog)
    for column, value in (
        (DbAuditLog.table_name, table_name),
        (DbAuditLog.actor_id, actor_id),
        (DbAuditLog.action, action),
        (DbAuditLog.row_pk, row_pk),
    ):
        if value is not None:
            stmt = stmt.where(column == value)
            count_stmt = count_stmt.where(column == value)
    total = await session.scalar(count_stmt)
    rows = (await session.scalars(
        stmt.order_by(DbAuditLog.seq.desc())
        .limit(limit).offset(offset)
    )).all()
    return list(rows), int(total or 0)
