"""Router Sync — delta + toàn bộ (Phần 3 §1.1, Đ26).

- ``GET /sync/delta?since=...``: phần thay đổi kể từ mốc (mốc phải
  có múi giờ, vd ``2026-12-09T00:00:00Z``).
- ``GET /sync/full``: toàn bộ Kho + dữ liệu cá nhân — client lấy
  khi đăng nhập lần đầu / sau khi reset tiến độ, vì reset xóa vật
  lý dòng progress nên delta KHÔNG thấy được dòng đã mất (Đ26 —
  hướng (a): tải lại toàn bộ khi đăng nhập, không thêm mốc).
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from app.models import User
from app.schemas import DeltaOut, FullCatalogOut
from app.services.sync import SyncService
from .deps import get_current_user, get_sync_service

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get("/delta", response_model=DeltaOut)
async def get_delta(
    since: datetime = Query(
        ...,
        description="Mốc ISO 8601 có múi giờ, vd 2026-12-09T00:00:00Z",
    ),
    user: User = Depends(get_current_user),
    service: SyncService = Depends(get_sync_service),
):
    return await service.get_delta(user_id=user.id, since=since)


@router.get("/full", response_model=FullCatalogOut)
async def get_full_catalog(
    user: User = Depends(get_current_user),
    service: SyncService = Depends(get_sync_service),
):
    return await service.get_full_catalog(user_id=user.id)
