"""Router Admin — thao tác quản trị cache server (bước 3, §5.4).

`POST /admin/cache/reload` tải lại toàn bộ RAM cache từ DB — dùng
sau seed/migration/sửa SQL tay (những lần ghi ngoài app mà task nền
60s chưa kịp bắt). Admin-only qua `require_admin` (role trong JWT).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.auth import AccessClaims
from app.services.catalog import CatalogService
from app.db import get_session
from .deps import get_catalog_service, require_admin

router = APIRouter(prefix="/admin", tags=["admin"])

# Tên 8 nhóm trong CatalogVersions (dùng khi serialize versions).
_GROUP_NAMES = (
    "courses",
    "lessons",
    "words",
    "occurrences",
    "grammar_points",
    "kanji",
    "foundations",
    "written_characters",
)


@router.post("/cache/reload")
async def reload_cache(
    claims: AccessClaims = Depends(require_admin),
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Tải lại toàn bộ RAM cache từ DB (bước 3, §5.4) — dùng chung
    preload (hoán đổi nguyên tử, chỉ khi toàn bộ thành công). Trả
    số dòng từng nhóm + version mới + thời gian tải."""
    result = await catalog.reload_cache()
    versions = await catalog.get_versions()
    assert versions is not None  # reload vừa xong → cache ready
    return {
        "counts": result.counts,
        "total_seconds": round(result.total_seconds, 3),
        "catalog_version": versions.catalog_version.isoformat(),
        "versions": {
            name: {
                "version": getattr(versions, name).version.isoformat(),
                "count": getattr(versions, name).count,
            }
            for name in _GROUP_NAMES
        },
    }


@router.get("/audit-logs")
async def list_audit_logs(
    action: str | None = None,
    entity_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
    claims: AccessClaims = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Nhật ký thao tác quản trị, mới nhất trước (Admin giai đoạn A).

    Chỉ admin; lọc theo action/entity_type; limit kẹp 1..200.
    """
    from sqlalchemy import func, select

    from app.models import AdminAuditLog, User
    from app.schemas import AdminAuditLogOut, PageOut

    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    conds = []
    if action:
        conds.append(AdminAuditLog.action == action)
    if entity_type:
        conds.append(AdminAuditLog.entity_type == entity_type)
    total = await session.scalar(
        select(func.count()).select_from(AdminAuditLog).where(*conds)
    )
    rows = (await session.execute(
        select(AdminAuditLog, User.username)
        .outerjoin(User, User.id == AdminAuditLog.actor_id)
        .where(*conds)
        .order_by(AdminAuditLog.created_at.desc(),
                  AdminAuditLog.id.desc())
        .limit(limit).offset(offset)
    )).all()
    items = []
    for row, username in rows:
        out = AdminAuditLogOut.model_validate(row)
        out.actor_username = username
        items.append(out)
    return PageOut[AdminAuditLogOut](
        items=items, total=total or 0, limit=limit, offset=offset
    )
