"""Router Words — từ tự tạo của user + quản trị Kho (Phần 3 §5).

- Tạo/sửa từ tự tạo là luồng 2 bước (§5.2): lần đầu chưa kèm lựa
  chọn mà gặp trùng thì service trả kết quả xung đột (kind
  "duplicate_custom" / "blocked") để giao diện hiện hộp chọn, KHÔNG
  phải lỗi HTTP; gọi lại kèm lựa chọn thì áp dụng.
- Mọi thao tác Kho (sửa/xóa/khôi phục/bầu cử) chỉ admin — cờ
  ``is_admin`` lấy từ claims JWT, service kiểm tra lại.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Response
from starlette.responses import JSONResponse

from app.models import User
from app.schemas import (
    CustomWordIn,
    CustomWordOut,
    CustomWordResultOut,
    CustomWordUpdateIn,
    ElectionResultOut,
    UpdateKhoWordIn,
    WordOut,
)
from app.services.auth import AccessClaims
from app.services.errors import NotFoundError
from app.services.words import WordService
from .deps import (
    get_current_claims,
    get_current_user,
    get_word_service,
    require_admin,
)

router = APIRouter(tags=["words"])


def _is_admin(claims: AccessClaims) -> bool:
    return "admin" in claims.roles


def _result_response(result) -> JSONResponse:
    """Kết quả tạo/sửa: 201 khi tạo mới, còn lại 200 (kể cả hộp chọn
    trùng — đó là kết quả nghiệp vụ, không phải lỗi)."""
    status = 201 if result.kind == "created" else 200
    return JSONResponse(
        status_code=status,
        content=CustomWordResultOut.model_validate(
            result, from_attributes=True
        ).model_dump(mode="json"),
    )


# -- Từ tự tạo ------------------------------------------------------------


@router.post("/custom-words")
async def create_custom_word(
    body: CustomWordIn,
    user: User = Depends(get_current_user),
    claims: AccessClaims = Depends(get_current_claims),
    service: WordService = Depends(get_word_service),
):
    # Admin tạo trùng Kho cùng bài được 2 lựa chọn (§5.2 (a1)) nên
    # is_admin lấy từ claims; user thường thì service chặn.
    return _result_response(
        await service.create_custom_word(
            user_id=user.id,
            lesson_id=body.lesson_id,
            written_form=body.written_form,
            reading=body.reading,
            meaning=body.meaning,
            is_admin="admin" in claims.roles,
            custom_duplicate_choice=body.custom_duplicate_choice,
            meaning_choice=body.meaning_choice,
            kho_same_lesson_admin_choice=body.kho_same_lesson_admin_choice,
        )
    )


@router.get("/custom-words", response_model=list[CustomWordOut])
async def list_custom_words(
    offset: int = 0,
    limit: int = 100,
    user: User = Depends(get_current_user),
    service: WordService = Depends(get_word_service),
):
    return await service.list_custom_words(
        user.id, offset=offset, limit=limit
    )


@router.get("/custom-words/{custom_word_id}", response_model=CustomWordOut)
async def get_custom_word(
    custom_word_id: UUID,
    user: User = Depends(get_current_user),
    service: WordService = Depends(get_word_service),
):
    row = await service.get_custom_word(user.id, custom_word_id)
    if row is None:
        raise NotFoundError(f"không có từ tự tạo {custom_word_id}")
    return row


@router.patch("/custom-words/{custom_word_id}")
async def update_custom_word(
    custom_word_id: UUID,
    body: CustomWordUpdateIn,
    user: User = Depends(get_current_user),
    claims: AccessClaims = Depends(get_current_claims),
    service: WordService = Depends(get_word_service),
):
    return _result_response(
        await service.update_custom_word(
            user_id=user.id,
            custom_word_id=custom_word_id,
            written_form=body.written_form,
            reading=body.reading,
            meaning=body.meaning,
            is_admin="admin" in claims.roles,
            custom_duplicate_choice=body.custom_duplicate_choice,
            meaning_choice=body.meaning_choice,
            kho_same_lesson_admin_choice=body.kho_same_lesson_admin_choice,
        )
    )


@router.post(
    "/custom-words/{custom_word_id}/soft-delete",
    response_model=CustomWordOut,
)
async def soft_delete_custom_word(
    custom_word_id: UUID,
    user: User = Depends(get_current_user),
    service: WordService = Depends(get_word_service),
):
    return await service.soft_delete_custom_word(
        user_id=user.id, custom_word_id=custom_word_id
    )


@router.post("/custom-words/{custom_word_id}/restore")
async def restore_custom_word(
    custom_word_id: UUID,
    user: User = Depends(get_current_user),
    service: WordService = Depends(get_word_service),
):
    return _result_response(
        await service.restore_custom_word(
            user_id=user.id, custom_word_id=custom_word_id
        )
    )


@router.delete("/custom-words/{custom_word_id}", status_code=204)
async def hard_delete_custom_word(
    custom_word_id: UUID,
    user: User = Depends(get_current_user),
    service: WordService = Depends(get_word_service),
):
    await service.hard_delete_custom_word(
        user_id=user.id, custom_word_id=custom_word_id
    )
    return Response(status_code=204)


# -- Quản trị Kho (admin) ---------------------------------------------------


@router.patch("/kho/words/{word_id}", response_model=WordOut)
async def update_kho_word(
    word_id: UUID,
    body: UpdateKhoWordIn,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
):
    return await service.update_kho_word(
        word_id=word_id,
        written_form=body.written_form,
        reading=body.reading,
        meaning=body.meaning,
        is_admin=True,
    )


@router.post("/kho/words/{word_id}/soft-delete", response_model=WordOut)
async def soft_delete_word(
    word_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
):
    return await service.soft_delete_word(word_id=word_id, is_admin=True)


@router.post("/kho/words/{word_id}/restore", response_model=WordOut)
async def restore_word(
    word_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
):
    return await service.restore_word(word_id=word_id, is_admin=True)


@router.post(
    "/kho/words/{word_id}/remove-origin",
    response_model=ElectionResultOut,
)
async def remove_origin_occurrence(
    word_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
):
    return await service.remove_origin_occurrence(
        word_id=word_id, is_admin=True
    )


@router.delete("/kho/words/{word_id}", status_code=204)
async def delete_word_from_kho(
    word_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
):
    await service.delete_word_from_kho(word_id=word_id, is_admin=True)
    return Response(status_code=204)


@router.post(
    "/kho/words/{word_id}/convert-matching",
    response_model=list[CustomWordResultOut],
)
async def convert_matching(
    word_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
):
    return await service.convert_custom_words_matching_kho_word(
        word_id=word_id, is_admin=True
    )
