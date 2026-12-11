"""Router Admin — thao tác quản trị cache server (bước 3, §5.4).

`POST /admin/cache/reload` tải lại toàn bộ RAM cache từ DB — dùng
sau seed/migration/sửa SQL tay (những lần ghi ngoài app mà task nền
60s chưa kịp bắt). Admin-only qua `require_admin` (role trong JWT).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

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
