"""Router Admin — thao tác quản trị cache server (bước 3, §5.4).

`POST /admin/cache/reload` tải lại toàn bộ RAM cache từ DB — dùng
sau seed/migration/sửa SQL tay (những lần ghi ngoài app mà task nền
60s chưa kịp bắt). Admin-only qua `require_admin` (role trong JWT).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.rate_limit import CACHE_RELOAD_LIMIT, _sync_user_key, limiter
from app.services.audit import list_audit, record_audit

from app.services.auth import AccessClaims
from app.services.catalog import CatalogService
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
@limiter.limit(CACHE_RELOAD_LIMIT, key_func=_sync_user_key)
async def reload_cache(
    request: Request,
    claims: AccessClaims = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Tải lại toàn bộ RAM cache từ DB (bước 3, §5.4) — dùng chung
    preload (hoán đổi nguyên tử, chỉ khi toàn bộ thành công). Trả
    số dòng từng nhóm + version mới + thời gian tải."""
    result = await catalog.reload_cache()
    await record_audit(session, actor_id=claims.user_id, action='cache.reload',
                       target_type='catalog_cache',
                       ip=request.client.host if request.client else None)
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


@router.get("/audit-log")
async def get_audit_log(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=1000000),
    claims: AccessClaims = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Audit log thao tác quản trị — chỉ admin, mới nhất trước, phân trang."""
    rows, total = await list_audit(session, limit=limit, offset=offset)
    return {
        "items": [
            {
                "id": str(r.id),
                "actor_id": str(r.actor_id) if r.actor_id else None,
                "action": r.action,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "summary": r.summary,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
        "total": total, "limit": limit, "offset": offset,
    }


@router.get("/db-audit-log")
async def get_db_audit_log(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=1000000),
    table_name: str | None = Query(None, max_length=63),
    action: str | None = Query(None, max_length=10),
    row_pk: str | None = Query(None, max_length=512),
    claims: AccessClaims = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Audit mọi ghi DB (trigger V32) — chỉ admin, mới nhất trước.

    Đọc audit là Read nhạy cảm nên tự ghi admin_audit_log
    action='db_audit.read' kèm bộ lọc (không ghi nội dung log).
    Không có endpoint sửa/xóa audit.
    """
    from app.services.audit import list_db_audit

    rows, total = await list_db_audit(
        session, limit=limit, offset=offset, table_name=table_name,
        action=action, row_pk=row_pk,
    )
    await record_audit(
        session, actor_id=claims.user_id, action="db_audit.read",
        target_type="db_audit_log",
        summary={"table_name": table_name, "action": action,
                 "row_pk": row_pk, "limit": limit, "offset": offset,
                 "returned": len(rows)},
        ip=request.client.host if request.client else None,
    )
    return {
        "items": [
            {
                "id": str(r.id),
                "seq": r.seq,
                "created_at": r.created_at.isoformat()
                if r.created_at else None,
                "action": r.action,
                "change_kind": r.change_kind,
                "table_name": r.table_name,
                "row_pk": r.row_pk,
                "row_pk_json": r.row_pk_json,
                "actor_id": str(r.actor_id) if r.actor_id else None,
                "actor_role": r.actor_role,
                "source": r.source,
                "request_id": r.request_id,
                "reason": r.reason,
                "ip": r.ip,
                "db_user": r.db_user,
                "before": r.before,
                "after": r.after,
                "diff": r.diff,
                "changed_columns": r.changed_columns,
            }
            for r in rows
        ],
        "total": total, "limit": limit, "offset": offset,
    }


@router.get("/abuse-alerts")
async def get_abuse_alerts(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=1000000),
    only_unreviewed: bool = Query(False),
    claims: AccessClaims = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Cảnh báo tải dữ liệu bất thường (chống crawl) — chỉ admin.

    Riêng tư tối thiểu: chỉ ip_hash + dải mạng đã che, không IP thô.
    Trả kèm số cảnh báo chưa xem để Admin biết cần rà soát.
    """
    from sqlalchemy import func, select

    from app.models.abuse import AbuseAlert

    stmt = select(AbuseAlert)
    if only_unreviewed:
        stmt = stmt.where(AbuseAlert.reviewed.is_(False))
    total = await session.scalar(
        select(func.count()).select_from(stmt.subquery())
    )
    unreviewed = await session.scalar(
        select(func.count())
        .select_from(AbuseAlert)
        .where(AbuseAlert.reviewed.is_(False))
    )
    rows = (
        await session.scalars(
            stmt.order_by(AbuseAlert.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "ip_hash": r.ip_hash,
                "ip_masked": r.ip_masked,
                "user_agent": r.user_agent,
                "reasons": r.reasons,
                "score": r.score,
                "full_count": r.full_count,
                "distinct_detail_paths": r.distinct_detail_paths,
                "request_count": r.request_count,
                "window_seconds": r.window_seconds,
                "path_counts": r.path_counts,
                "reviewed": r.reviewed,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
        "total": total or 0,
        "unreviewed": unreviewed or 0,
        "limit": limit,
        "offset": offset,
    }


@router.post("/abuse-alerts/{alert_id}/review")
async def review_abuse_alert(
    alert_id: "UUID",
    claims: AccessClaims = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Đánh dấu cảnh báo đã xem (không sửa nội dung cảnh báo)."""
    from fastapi import HTTPException

    from app.models.abuse import AbuseAlert

    row = await session.get(AbuseAlert, alert_id)
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    if not row.reviewed:
        row.reviewed = True
        await session.commit()
    return {"id": str(row.id), "reviewed": True}
