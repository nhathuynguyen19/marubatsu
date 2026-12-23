"""Router Words — từ tự tạo của user + quản trị Kho (Phần 3 §5).

- Tạo/sửa từ tự tạo là luồng 2 bước (§5.2): lần đầu chưa kèm lựa
  chọn mà gặp trùng custom thì service trả kết quả xung đột (kind
  "duplicate_custom") để giao diện hiện hộp chọn, KHÔNG phải lỗi
  HTTP; gọi lại kèm lựa chọn thì áp dụng. Trùng Kho cùng bài (a1)
  thì thành link ngay, không qua hộp chọn.
- Mọi thao tác Kho (sửa/xóa/khôi phục/bầu cử) chỉ admin — cờ
  ``is_admin`` lấy từ claims JWT, service kiểm tra lại.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from starlette.responses import JSONResponse

from app.models import User
from app.rate_limit import (
    KHO_HEAVY_LIMIT,
    KHO_WRITE_LIMIT,
    _sync_user_key,
    limiter,
)
from app.schemas import (
    CustomWordIn,
    CustomWordOut,
    CustomWordResultOut,
    CustomWordUpdateIn,
    ElectionResultOut,
    HardDeleteWordImpactOut,
    UpdateKhoWordIn,
    WordOut,
)
from app.services.auth import AccessClaims
from app.services.catalog import CatalogService
from app.services.errors import NotFoundError
from app.services.words import WordService
from .deps import (
    get_catalog_service,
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
    catalog: CatalogService = Depends(get_catalog_service),
):
    # Trùng Kho cùng bài (a1) thì cả user + admin đều thành link ở
    # service (Đ16 luật làm lại, anh duyệt 11/12 ~07:03) — không còn
    # đường chặn/link/edit_kho nào trong luồng Bổ sung.
    result = await service.create_custom_word(
        user_id=user.id,
        lesson_id=body.lesson_id,
        written_form=body.written_form,
        reading=body.reading,
        meaning=body.meaning,
        is_admin="admin" in claims.roles,
        custom_duplicate_choice=body.custom_duplicate_choice,
        meaning_choice=body.meaning_choice,
    )
    # Bước 3 cache server: chỉ nhánh nối link (admin) mới chèn
    # occurrence chung — occurrence đó vào RAM ngay; các nhánh khác
    # chỉ ghi bảng user (không đụng cache chung).
    if result.occurrence is not None:
        # Kèm word: link ở bài sớm hơn có thể đã đổi bài gốc
        # (lesson_id) — write-through cả từ lẫn occurrence.
        await catalog.sync_cache_after_write(
            words=[result.word] if result.word is not None else [],
            occurrences=[result.occurrence],
        )
    return _result_response(result)


@router.get("/custom-words", response_model=list[CustomWordOut])
async def list_custom_words(
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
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
    catalog: CatalogService = Depends(get_catalog_service),
):
    result = await service.update_custom_word(
        user_id=user.id,
        custom_word_id=custom_word_id,
        written_form=body.written_form,
        reading=body.reading,
        meaning=body.meaning,
        is_admin="admin" in claims.roles,
        custom_duplicate_choice=body.custom_duplicate_choice,
        meaning_choice=body.meaning_choice,
    )
    # Bước 3 cache server: như create_custom_word — chỉ nhánh nối
    # link (admin) mới chèn occurrence chung.
    if result.occurrence is not None:
        # Kèm word: link ở bài sớm hơn có thể đã đổi bài gốc
        # (lesson_id) — write-through cả từ lẫn occurrence.
        await catalog.sync_cache_after_write(
            words=[result.word] if result.word is not None else [],
            occurrences=[result.occurrence],
        )
    return _result_response(result)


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
@limiter.limit(KHO_WRITE_LIMIT, key_func=_sync_user_key)
async def update_kho_word(
    request: Request,
    word_id: UUID,
    body: UpdateKhoWordIn,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
    catalog: CatalogService = Depends(get_catalog_service),
):
    word = await service.update_kho_word(
        word_id=word_id,
        written_form=body.written_form,
        reading=body.reading,
        meaning=body.meaning,
        dictionary_form=body.dictionary_form,
        dictionary_reading=body.dictionary_reading,
        part_of_speech=body.part_of_speech,
        aliases=body.aliases,
        is_admin=True,
    )
    if getattr(word, "_kho_noop", False):
        return word
    # Bước 3 cache server: write-through từ vừa sửa + tái kiểm tra
    # ngay (bắt Đ18 tạo occurrence mà response không trả về).
    await catalog.sync_cache_after_write(words=[word])
    return word


@router.post("/kho/words/{word_id}/soft-delete", response_model=WordOut)
@limiter.limit(KHO_WRITE_LIMIT, key_func=_sync_user_key)
async def soft_delete_word(
    request: Request,
    word_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
    catalog: CatalogService = Depends(get_catalog_service),
):
    word = await service.soft_delete_word(word_id=word_id, is_admin=True)
    await catalog.sync_cache_after_write(words=[word])
    return word


@router.post("/kho/words/{word_id}/restore", response_model=WordOut)
@limiter.limit(KHO_WRITE_LIMIT, key_func=_sync_user_key)
async def restore_word(
    request: Request,
    word_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
    catalog: CatalogService = Depends(get_catalog_service),
):
    word = await service.restore_word(word_id=word_id, is_admin=True)
    if getattr(word, "_kho_noop", False):
        return word
    await catalog.sync_cache_after_write(words=[word])
    return word


@router.get(
    "/kho/words/{word_id}/hard-delete-impact",
    response_model=HardDeleteWordImpactOut,
)
@limiter.limit(KHO_HEAVY_LIMIT, key_func=_sync_user_key)
async def preview_hard_delete_word(
    request: Request,
    word_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
):
    return await service.preview_hard_delete_word(
        word_id=word_id, is_admin=True
    )


@router.post(
    "/kho/words/{word_id}/remove-origin",
    response_model=ElectionResultOut,
)
@limiter.limit(KHO_HEAVY_LIMIT, key_func=_sync_user_key)
async def remove_origin_occurrence(
    request: Request,
    word_id: UUID,
    confirm_progress_destruction: bool = False,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
    catalog: CatalogService = Depends(get_catalog_service),
):
    result = await service.remove_origin_occurrence(
        word_id=word_id,
        is_admin=True,
        confirm_progress_destruction=confirm_progress_destruction,
    )
    # Bước 3 cache server: "elected" → từ chủ đổi bài + occurrence
    # gốc bị gỡ; "deleted" → từ bị xóa hẳn (tombstone đã ghi lúc
    # xóa DB) + occurrence gốc bị gỡ.
    if result.kind == "deleted":
        await catalog.sync_cache_after_write(
            hard_deleted_word_ids=[result.word_id],
            deleted_occurrence_ids=(
                [result.deleted_occurrence_id]
                if result.deleted_occurrence_id is not None
                else []
            ),
        )
    else:
        await catalog.sync_cache_after_write(
            words=[result.word] if result.word is not None else [],
            deleted_occurrence_ids=(
                [result.deleted_occurrence_id]
                if result.deleted_occurrence_id is not None
                else []
            ),
        )
    return result


@router.delete("/kho/words/{word_id}", status_code=204)
@limiter.limit(KHO_HEAVY_LIMIT, key_func=_sync_user_key)
async def delete_word_from_kho(
    request: Request,
    word_id: UUID,
    confirm_progress_destruction: bool = False,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
    catalog: CatalogService = Depends(get_catalog_service),
):
    await service.delete_word_from_kho(
        word_id=word_id,
        is_admin=True,
        confirm_progress_destruction=confirm_progress_destruction,
    )
    # Bước 3 cache server: gỡ từ + occurrences của nó khỏi RAM;
    # tombstone id đã ghi lúc xóa DB (bước Q3) nên delta từ RAM trả
    # id này trong deleted_word_ids.
    await catalog.sync_cache_after_write(
        hard_deleted_word_ids=[word_id]
    )
    return Response(status_code=204)


@router.post(
    "/kho/words/{word_id}/convert-matching",
    response_model=list[CustomWordResultOut],
)
@limiter.limit(KHO_HEAVY_LIMIT, key_func=_sync_user_key)
async def convert_matching(
    request: Request,
    word_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    service: WordService = Depends(get_word_service),
    catalog: CatalogService = Depends(get_catalog_service),
):
    results = await service.convert_custom_words_matching_kho_word(
        word_id=word_id, is_admin=True
    )
    # Bước 3 cache server: mỗi custom trùng cặp được chuyển thành
    # link chung qua 1 occurrence mới (hoặc tái dùng occurrence đã
    # có) — đưa vào RAM ngay.
    await catalog.sync_cache_after_write(
        occurrences=[
            r.occurrence for r in results if r.occurrence is not None
        ]
    )
    return results
