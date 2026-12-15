"""Router kiến thức nền Kho — quản trị (admin, Đ15).

Kiến thức nền tảng (vd nhóm động từ, thể từ điển) cho trang Quản trị >
Kiến thức nền. Chỉ admin; user thường 403 qua `require_admin`.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.rate_limit import KHO_WRITE_LIMIT, _sync_user_key, limiter
from app.services.audit import record_audit

from app.schemas import (
    FoundationIn,
    FoundationOut,
    FoundationUpdateIn,
    PageOut,
)
from app.services.auth import AccessClaims
from app.services.catalog import CatalogService
from .deps import get_catalog_service, require_admin

router = APIRouter(prefix="/kho/foundations", tags=["kho"])


@router.post("", response_model=FoundationOut, status_code=201)
@limiter.limit(KHO_WRITE_LIMIT, key_func=_sync_user_key)
async def create_foundation(
    request: Request,
    body: FoundationIn,
    claims: AccessClaims = Depends(require_admin),
    catalog: CatalogService = Depends(get_catalog_service),
    session: AsyncSession = Depends(get_session),
):
    row = await catalog.create_foundation(
        is_admin=True, **body.model_dump()
    )
    # Bước 3 cache server: write-through dòng vừa tạo + tái kiểm
    # tra ngay.
    if getattr(row, "_kho_noop", False):
        return row
    await catalog.sync_cache_after_write(foundations=[row])
    await record_audit(session, actor_id=claims.user_id, action='foundation.create', target_type='foundation', target_id=row.id, summary={'topic': getattr(row,'topic',None), 'slug': getattr(row,'slug',None)})
    return row


@router.get("", response_model=PageOut[FoundationOut])
async def list_foundations(
    is_deleted: bool | None = None,
    limit: int | None = Query(None, ge=1, le=10000),
    offset: int = Query(0, ge=0, le=1000000),
    claims: AccessClaims = Depends(require_admin),
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Danh sách admin của kiến thức nền (lọc trạng thái xóa mềm).
    Không truyền limit thì trả tất cả; luôn trả `total`."""
    items, total = await catalog.list_foundations(
        is_deleted=is_deleted,
        offset=offset,
        limit=limit,
    )
    return PageOut[FoundationOut](
        items=items, total=total, limit=limit, offset=offset
    )


@router.get("/groups")
async def foundation_groups(
    claims: AccessClaims = Depends(require_admin),
    catalog: CatalogService = Depends(get_catalog_service),
):
    items, _ = await catalog.list_foundations(limit=10000)
    groups = sorted(
        {getattr(x, "group_name", None) or x.topic for x in items}
    )
    return {"groups": groups[:15], "total": len(groups)}


@router.patch("/{foundation_id}", response_model=FoundationOut)
@limiter.limit(KHO_WRITE_LIMIT, key_func=_sync_user_key)
async def update_foundation(
    request: Request,
    foundation_id: UUID,
    body: FoundationUpdateIn,
    claims: AccessClaims = Depends(require_admin),
    catalog: CatalogService = Depends(get_catalog_service),
    session: AsyncSession = Depends(get_session),
):
    """Sửa kiến thức nền — chỉ sửa trường được gửi lên
    (`exclude_unset`); `is_deleted=False` để khôi phục mục đã xóa
    mềm."""
    row = await catalog.update_foundation(
        foundation_id=foundation_id,
        is_admin=True,
        **body.model_dump(exclude_unset=True),
    )
    # Bước 3 cache server: write-through dòng vừa sửa (kể cả khôi
    # phục qua is_deleted=False) + tái kiểm tra ngay.
    if getattr(row, "_kho_noop", False):
        return row
    await catalog.sync_cache_after_write(foundations=[row])
    await record_audit(session, actor_id=claims.user_id, action='foundation.update', target_type='foundation', target_id=row.id, summary={'topic': getattr(row,'topic',None), 'slug': getattr(row,'slug',None)})
    return row


@router.delete("/{foundation_id}", response_model=FoundationOut)
@limiter.limit(KHO_WRITE_LIMIT, key_func=_sync_user_key)
async def delete_foundation(
    request: Request,
    foundation_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    catalog: CatalogService = Depends(get_catalog_service),
    session: AsyncSession = Depends(get_session),
):
    """Xóa mềm kiến thức nền: is_deleted=True, khôi phục được qua
    PATCH với is_deleted=False (như điểm ngữ pháp)."""
    row = await catalog.delete_foundation(
        foundation_id=foundation_id, is_admin=True
    )
    # Bước 3 cache server: write-through gỡ dòng khỏi RAM + tái
    # kiểm tra ngay.
    await catalog.sync_cache_after_write(foundations=[row])
    await record_audit(session, actor_id=claims.user_id, action='foundation.delete', target_type='foundation', target_id=row.id, summary={'topic': getattr(row,'topic',None), 'slug': getattr(row,'slug',None)})
    return row
