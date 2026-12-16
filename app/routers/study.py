"""Router Study — chấm điểm + trạng thái học (Phần 3 §3, §4.6).

- Chấm: trình duyệt tính FSRS rồi gửi difficulty/stability lên;
  server chỉ chạy máy trạng thái + luật từ chối (§3.2, §3.4).
- Reset tiến độ = xóa vật lý dòng (Đ26): delta sync không thấy
  được dòng đã mất nên client phải lấy lại toàn bộ tiến độ khi
  đăng nhập (GET /sync/full) — router này chỉ làm đúng service.
- Lưu trạng thái: chỉ đổi trường nào client gửi (dùng exclude_unset);
  gửi null nghĩa là xóa giá trị đó.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response

from app.models import User
from app.schemas import (
    GradeCustomWordIn,
    GradeHistoryOut,
    GradeRollbackIn,
    GradeRollbackOut,
    GradeWordIn,
    LearningProgressOut,
    SaveStateIn,
    SidebarStateIn,
    SidebarStateOut,
    UserStudyStateOut,
)
from app.services.errors import NotFoundError
from app.services.grading import GradingService
from app.services.study_state import StudyStateService
from .deps import (
    get_current_user,
    get_grading_service,
    get_study_state_service,
)

router = APIRouter(prefix="/study", tags=["study"])


@router.post("/grade-word", response_model=LearningProgressOut)
async def grade_word(
    body: GradeWordIn,
    user: User = Depends(get_current_user),
    service: GradingService = Depends(get_grading_service),
):
    return await service.grade_word(
        user_id=user.id,
        word_id=body.word_id,
        grade=body.grade,
        difficulty=body.difficulty,
        stability=body.stability,
        client_event_id=body.client_event_id,
        source=body.source,
    )


@router.post("/grade-custom-word", response_model=LearningProgressOut)
async def grade_custom_word(
    body: GradeCustomWordIn,
    user: User = Depends(get_current_user),
    service: GradingService = Depends(get_grading_service),
):
    return await service.grade_custom_word(
        user_id=user.id,
        custom_word_id=body.custom_word_id,
        grade=body.grade,
        difficulty=body.difficulty,
        stability=body.stability,
        client_event_id=body.client_event_id,
        source=body.source,
    )


@router.post("/grade-rollback", response_model=GradeRollbackOut)
async def rollback_grade(
    body: GradeRollbackIn,
    user: User = Depends(get_current_user),
    service: GradingService = Depends(get_grading_service),
):
    """Huy lan cham moi nhat; progress null = ve chua cham."""
    row = await service.rollback_grade(
        user_id=user.id, word_id=body.word_id,
        custom_word_id=body.custom_word_id,
        expected_client_event_id=body.expected_client_event_id,
        rollback_event_id=body.rollback_event_id,
    )
    return {"progress": row}


@router.get(
    "/grade-history", response_model=list[GradeHistoryOut]
)
async def list_grade_history(
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=500),
    word_id: UUID | None = None,
    custom_word_id: UUID | None = None,
    user: User = Depends(get_current_user),
    service: GradingService = Depends(get_grading_service),
):
    """Lịch sử chấm của chính user, mới nhất trước (lưu hết)."""
    return await service.list_grade_history(
        user.id, offset=offset, limit=limit,
        word_id=word_id, custom_word_id=custom_word_id,
    )


@router.get(
    "/progress/word/{word_id}", response_model=LearningProgressOut
)
async def get_progress(
    word_id: UUID,
    user: User = Depends(get_current_user),
    service: GradingService = Depends(get_grading_service),
):
    row = await service.get_progress(user.id, word_id)
    if row is None:
        raise NotFoundError(f"chưa có tiến độ cho từ {word_id}")
    return row


@router.get(
    "/progress/custom/{custom_word_id}",
    response_model=LearningProgressOut,
)
async def get_custom_word_progress(
    custom_word_id: UUID,
    user: User = Depends(get_current_user),
    service: GradingService = Depends(get_grading_service),
):
    row = await service.get_custom_word_progress(user.id, custom_word_id)
    if row is None:
        raise NotFoundError(
            f"chưa có tiến độ cho từ tự tạo {custom_word_id}"
        )
    return row


@router.delete("/progress/word/{word_id}", status_code=204)
async def reset_progress(
    word_id: UUID,
    user: User = Depends(get_current_user),
    service: GradingService = Depends(get_grading_service),
):
    await service.reset_progress(user_id=user.id, word_id=word_id)
    return Response(status_code=204)


@router.delete("/progress/custom/{custom_word_id}", status_code=204)
async def reset_custom_word_progress(
    custom_word_id: UUID,
    user: User = Depends(get_current_user),
    service: GradingService = Depends(get_grading_service),
):
    await service.reset_custom_word_progress(
        user_id=user.id, custom_word_id=custom_word_id
    )
    return Response(status_code=204)


@router.get("/states/sidebar", response_model=SidebarStateOut)
async def get_sidebar(
    user: User = Depends(get_current_user),
    service: StudyStateService = Depends(get_study_state_service),
):
    """Đọc trạng thái thu gọn sidebar, chưa chọn thì mở."""
    state = await service.get_state(user.id, "study")
    return SidebarStateOut(
        sidebar_is_collapsed=bool(
            state and state.sidebar_is_collapsed
        )
    )


@router.put("/states/sidebar", response_model=SidebarStateOut)
async def save_sidebar(
    body: SidebarStateIn,
    user: User = Depends(get_current_user),
    service: StudyStateService = Depends(get_study_state_service),
):
    """Ghi trạng thái thu gọn sidebar theo tài khoản."""
    await service.save_state(
        user.id,
        "study",
        sidebar_is_collapsed=body.sidebar_is_collapsed,
        selected_lesson_ids=getattr(body, "selected_lesson_ids", None),
    )
    return SidebarStateOut(
        sidebar_is_collapsed=body.sidebar_is_collapsed
    )


@router.get("/states", response_model=list[UserStudyStateOut])
async def list_states(
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    user: User = Depends(get_current_user),
    service: StudyStateService = Depends(get_study_state_service),
):
    return await service.list_states(user.id, offset=offset, limit=limit)


@router.get("/states/{scope_key}", response_model=UserStudyStateOut)
async def get_state(
    scope_key: Annotated[str, Path(max_length=100)],
    user: User = Depends(get_current_user),
    service: StudyStateService = Depends(get_study_state_service),
):
    state = await service.get_state(user.id, scope_key)
    if state is None:
        raise NotFoundError(f"chưa có trạng thái học {scope_key}")
    return state


@router.put("/states/{scope_key}", response_model=UserStudyStateOut)
async def save_state(
    scope_key: Annotated[str, Path(max_length=100)],
    body: SaveStateIn,
    user: User = Depends(get_current_user),
    service: StudyStateService = Depends(get_study_state_service),
):
    # Chỉ truyền trường client gửi (exclude_unset) — service dùng
    # sentinel _UNSET để phân biệt "không truyền" với "truyền null".
    return await service.save_state(
        user.id, scope_key, **body.model_dump(exclude_unset=True)
    )


@router.delete("/states/{scope_key}", status_code=204)
async def reset_state(
    scope_key: Annotated[str, Path(max_length=100)],
    user: User = Depends(get_current_user),
    service: StudyStateService = Depends(get_study_state_service),
):
    await service.reset_state(user.id, scope_key)
    return Response(status_code=204)
