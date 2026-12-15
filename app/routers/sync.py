"""Router Sync — delta + toàn bộ (Phần 3 §1.1, Đ26).

- ``GET /sync/version`` (công khai): version nhẹ của Kho — client
  kiểm tra trước khi lấy delta; mốc đồng bộ là `catalog_version`,
  không phải `now` (xem ``app.services.catalog_versions``).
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
  `mode="merge"` (Q4, §6.4.1): tiến độ gộp theo từng trường, chỉ
  dùng cho lần đồng bộ lúc đăng nhập qua modal; trạng thái vẫn
  newer-wins ở cả 2 mode.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response
from fastapi.responses import JSONResponse

from app.models import User
from app.heavy_queue import heavy_api_slot
from app.rate_limit import (
    SYNC_DELTA_LIMIT,
    SYNC_FULL_LIMIT,
    _sync_user_key,
    limiter,
)
from app.schemas import (
    CatalogVersionsOut,
    CustomWordOut,
    DeltaOut,
    FullCatalogOut,
    GroupVersionOut,
    LearningProgressOut,
    SyncPushIn,
    SyncPushSlimOut,
    SyncVersionOut,
    UserStudyStateOut,
)
from app.services.catalog_versions import GroupVersion
from app.services.ranking_cache import invalidate_ranking_cache
from app.services.sync import (
    CustomWordPushItem,
    ProgressPushItem,
    RollbackPushItem,
    StatePushItem,
    SyncService,
)
from .deps import (
    get_current_user,
    get_sync_service,
    record_last_sync_background,
)

router = APIRouter(prefix="/sync", tags=["sync"])


def _group_out(group: GroupVersion) -> GroupVersionOut:
    # Pydantic không nhận dataclass GroupVersion thẳng vào field
    # model lồng nhau khi dựng SyncVersionOut trực tiếp (chỉ đường
    # response_model mới tự chuyển) nên đổi tường minh ở đây.
    return GroupVersionOut(version=group.version, count=group.count)


@router.get("/version", response_model=SyncVersionOut)
async def get_version(
    response: Response,
    service: SyncService = Depends(get_sync_service),
):
    """Version nhẹ của Kho (công khai — dữ liệu Kho công khai):
    client kiểm tra trước khi lấy delta. `now` chỉ để tham khảo;
    mốc đồng bộ cho lần sau là `catalog_version`, không phải `now`."""
    # Du lieu cong khai (version+counts): HTTP cache 30s gop request
    # version lap (gop dong bo ngam 13/12); catalog doi cham toi da
    # 30s + revalidate RAM 60s nhu truoc. Middleware khong ghi de
    # khi response da co Cache-Control.
    response.headers["Cache-Control"] = "public, max-age=30"
    versions = await service.get_versions()
    return SyncVersionOut(
        now=datetime.now(timezone.utc),
        catalog_version=versions.catalog_version,
        courses=_group_out(versions.courses),
        lessons=_group_out(versions.lessons),
        words=_group_out(versions.words),
        occurrences=_group_out(versions.occurrences),
        grammar_points=_group_out(versions.grammar_points),
        kanji=_group_out(versions.kanji),
        foundations=_group_out(versions.foundations),
        written_characters=_group_out(versions.written_characters),
    )


@router.get(
    "/delta",
    response_model=DeltaOut,
    # Slim A (giải pháp 1): bỏ field null khỏi payload (xem /catalog/full).
    response_model_exclude_none=True,
)
@limiter.limit(SYNC_DELTA_LIMIT, key_func=_sync_user_key)
async def get_delta(
    request: Request,
    since: datetime = Query(
        ...,
        description="Mốc ISO 8601 có múi giờ, vd 2026-12-09T00:00:00Z",
    ),
    user: User = Depends(get_current_user),
    service: SyncService = Depends(get_sync_service),
    _slot: None = Depends(heavy_api_slot),
):
    return await service.get_delta(user_id=user.id, since=since)


@router.get(
    "/full",
    response_model=FullCatalogOut,
    # Slim A (giải pháp 1): bỏ field null khỏi payload (xem /catalog/full).
    response_model_exclude_none=True,
)
@limiter.limit(SYNC_FULL_LIMIT, key_func=_sync_user_key)
async def get_full_catalog(
    request: Request,
    user: User = Depends(get_current_user),
    service: SyncService = Depends(get_sync_service),
    _slot: None = Depends(heavy_api_slot),
):
    return await service.get_full_catalog(user_id=user.id)


@router.post(
    "/push",
    response_model=FullCatalogOut,
    # Slim A (giải pháp 1): bỏ field null khỏi payload (xem /catalog/full)
    # — push trả FullCatalogOut (cùng shape với /sync/full).
    response_model_exclude_none=True,
)
async def push_progress(
    body: SyncPushIn,
    background: BackgroundTasks,
    slim: bool = Query(
        False,
        description="1 = response gọn chỉ phần đã gộp, không catalog",
    ),
    user: User = Depends(get_current_user),
    service: SyncService = Depends(get_sync_service),
    _slot: None = Depends(heavy_api_slot),
):
    """Đẩy tiến độ + trạng thái từ cache client lên để gộp, rồi trả
    toàn bộ FullCatalog đã gộp (client thay cache 1 lần), hoặc
    response gọn SyncPushSlimOut khi `?slim=1` (chỉ phần đã gộp,
    không catalog — sync thường của client mới).
    `mode="merge"` (Q4): tiến độ gộp theo từng trường — chỉ dùng cho
    lần đồng bộ lúc đăng nhập qua modal."""
    result = await service.push(
        user_id=user.id,
        mode=body.mode,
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
                grade=item.grade,
                client_event_id=item.client_event_id,
                graded_at=item.graded_at,
                source=item.source,
            )
            for item in body.progress
        ],
        states=[
            StatePushItem(
                scope_key=item.scope_key,
                current_word_id=item.current_word_id,
                current_course_id=item.current_course_id,
                current_lesson_id=item.current_lesson_id,
                grammar_course_id=item.grammar_course_id,
                grammar_lesson_id=item.grammar_lesson_id,
                sidebar_is_collapsed=item.sidebar_is_collapsed,
                guide_seen=item.guide_seen,
                selected_lesson_ids=item.selected_lesson_ids,
                checkpoint=item.checkpoint,
                write_mode=item.write_mode,
                sound_on=item.sound_on,
                sound_volume=item.sound_volume,
                updated_at=item.updated_at,
            )
            for item in body.states
        ],
        custom_words=[
            CustomWordPushItem(
                client_id=item.client_id,
                lesson_id=item.lesson_id,
                written_form=item.written_form,
                reading=item.reading,
                meaning=item.meaning,
            )
            for item in body.custom_words
        ],
        rollbacks=[
            RollbackPushItem(
                word_id=item.word_id,
                custom_word_id=item.custom_word_id,
                expected_client_event_id=item.expected_client_event_id,
                rollback_event_id=item.rollback_event_id,
            )
            for item in body.rollbacks
        ],
        slim=slim,
        pull_since=body.pull_since if slim else None,
    )
    # Hàng đợi chấm local tính điểm kỳ lúc sync nên invalidate
    # mọi kỳ (trước đây sync không sinh điểm, chỉ trọn đời).
    invalidate_ranking_cache()
    background.add_task(record_last_sync_background, user.id)
    if slim:
        out = SyncPushSlimOut(
            progress=[
                LearningProgressOut.model_validate(row)
                for row in result.progress
            ],
            study_states=[
                UserStudyStateOut.model_validate(row)
                for row in result.study_states
            ],
            custom_words=[
                CustomWordOut.model_validate(row)
                for row in result.custom_words
            ],
            deleted_custom_word_ids=result.deleted_custom_word_ids,
            versions=(
                CatalogVersionsOut.model_validate(result.versions)
                if result.versions is not None
                else None
            ),
            server_now=result.server_now,
            progress_total=result.progress_total,
        )
        return JSONResponse(
            content=out.model_dump(mode="json", exclude_none=True)
        )
    return result
