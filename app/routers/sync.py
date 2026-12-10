"""Router Sync — delta + toàn bộ (Phần 3 §1.1, Đ26).

- ``GET /sync/delta?since=...``: phần thay đổi kể từ mốc (mốc phải
  có múi giờ, vd ``2026-12-09T00:00:00Z``).
- ``GET /sync/full``: toàn bộ Kho + dữ liệu cá nhân — client lấy
  khi đăng nhập lần đầu / sau khi reset tiến độ, vì reset xóa vật
  lý dòng progress nên delta KHÔNG thấy được dòng đã mất (Đ26 —
  hướng (a): tải lại toàn bộ khi đăng nhập, không thêm mốc).
``POST /sync/push``: đẩy tiến độ + trạng thái trong cache client
  lên server theo lô để gộp (luật mới-hơn-thắng theo
  last_marked_at / updated_at), trả lại toàn bộ FullCatalog đã gộp
  để client thay cache 1 lần (anh dặn 12:35, 10/12 — chấm thì lưu
  cache, bấm Sync / reload khi đã đăng nhập thì đẩy rồi sync về).
  Cần đăng nhập (guest chỉ lưu cache, không đồng bộ được).
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from app.models import User
from app.schemas import DeltaOut, FullCatalogOut, SyncPushIn
from app.services.sync import ProgressPushItem, StatePushItem, SyncService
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


@router.post("/push", response_model=FullCatalogOut)
async def push_progress(
    body: SyncPushIn,
    user: User = Depends(get_current_user),
    service: SyncService = Depends(get_sync_service),
):
    """Đẩy tiến độ + trạng thái từ cache client lên để gộp, rồi trả
    toàn bộ FullCatalog đã gộp (client thay cache 1 lần)."""
    return await service.push(
        user_id=user.id,
        progress=[
            ProgressPushItem(
                word_id=item.word_id,
                custom_word_id=item.custom_word_id,
                mastery_level=item.mastery_level,
                last_marked_at=item.last_marked_at,
                reps=item.reps,
                difficulty=item.difficulty,
                stability=item.stability,
                ever_known=item.ever_known,
            )
            for item in body.progress
        ],
        states=[
            StatePushItem(
                scope_key=item.scope_key,
                current_word_id=item.current_word_id,
                checkpoint=item.checkpoint,
                write_mode=item.write_mode,
                sound_on=item.sound_on,
                sound_volume=item.sound_volume,
                updated_at=item.updated_at,
            )
            for item in body.states
        ],
    )
