"""Router Catalog — đọc nội dung Kho (chỉ đọc, không cần đăng nhập).

Nội dung Kho là dữ liệu chung, user nào cũng đọc được (§1, §7.9);
chỉ pipeline import/build mới ghi (không có endpoint ghi ở đây).
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from pydantic import BeforeValidator

from app.heavy_queue import heavy_api_slot
from app.http_etag import if_none_match_matches
from app.rate_limit import (
    CATALOG_DELTA_LIMIT,
    CATALOG_FULL_LIMIT,
    KHO_WRITE_LIMIT,
    _sync_user_key,
    limiter,
)
from app.schemas import (
    CatalogDeltaOut,
    FoundationListOut,
    FoundationOut,
    CourseOut,
    GrammarPointIn,
    GrammarPointListOut,
    GrammarPointOut,
    GrammarPointPatch,
    GrammarTabOut,
    GrammarTabStateIn,
    KanjiOut,
    LessonOut,
    PublicCatalogOut,
    WordCharacterOut,
    WordOccurrenceOut,
    WordOut,
    WrittenCharacterOut,
    strip_optional_enum,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.services.audit import record_audit
from app.services.catalog import CatalogService
from app.services.errors import NotFoundError
from app.models import User
from app.services.auth import AccessClaims
from app.services.study_state import StudyStateService
from .deps import (
    get_catalog_service,
    get_current_user,
    get_study_state_service,
    require_admin,
)

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/foundations")
async def public_foundations(
    group_name: str | None = Query(None, max_length=100),
    level: str | None = Query(None, max_length=50),
    tag: str | None = Query(None, max_length=100),
    q: str | None = Query(None, max_length=200),
    light: bool = False,
    catalog: CatalogService = Depends(get_catalog_service),
):
    """List Kiến thức nền công khai, lọc group/level/tag + tìm q.

    Mặc định trả đầy đủ content (tương thích UI hiện tại);
    `light=true` trả thẻ nhẹ không content/example (V27).
    """
    items, _ = await catalog.list_foundations(
        is_deleted=False,
        public_only=True,
        limit=10000,
        group_name=group_name,
        level=level,
        tag=tag,
        q=q,
    )
    items = [x for x in items if getattr(x, "is_public", True)]
    if light:
        return [
            FoundationListOut.model_validate(x).model_dump(mode="json")
            for x in items
        ]
    return [
        FoundationOut.model_validate(x).model_dump(mode="json")
        for x in items
    ]


@router.get("/foundations/{foundation_id}", response_model=FoundationOut)
async def public_foundation_detail(
    foundation_id: UUID,
    catalog: CatalogService = Depends(get_catalog_service),
):
    return await catalog.get_foundation(foundation_id)


@router.get(
    "/full",
    response_model=PublicCatalogOut,
    # Slim A (giải pháp 1): bỏ field null khỏi payload (lesson `url`
    # null, grammar `canonical_point_id` null, ...) — chỉ bỏ khi null,
    # giá trị khác null vẫn giữ.
    response_model_exclude_none=True,
)
@limiter.limit(CATALOG_FULL_LIMIT)
async def get_full_catalog(
    request: Request,
    catalog: CatalogService = Depends(get_catalog_service),
    _slot: None = Depends(heavy_api_slot),
):
    # Tải trước đầy đủ 1 lần (§1.1): tra cứu/lọc/ngữ pháp chạy trong
    # cache, không gọi DB mỗi lần; không cần đăng nhập, không có dữ
    # liệu cá nhân. Đã đăng nhập thì dùng GET /sync/full để kèm thêm
    # dữ liệu cá nhân (từ tự tạo, tiến độ, state học).
    return await catalog.get_full_catalog()


@router.get(
    "/delta",
    response_model=CatalogDeltaOut,
    # Slim A (giải pháp 1): bỏ field null khỏi payload (xem /full).
    response_model_exclude_none=True,
)
@limiter.limit(CATALOG_DELTA_LIMIT)
async def get_catalog_delta(
    request: Request,
    since: datetime = Query(
        ...,
        description="Mốc ISO 8601 có múi giờ, vd 2026-12-09T00:00:00Z",
    ),
    catalog: CatalogService = Depends(get_catalog_service),
    _slot: None = Depends(heavy_api_slot),
):
    """Phần thay đổi của Kho kể từ `since` — công khai (dữ liệu Kho
    công khai), không cần đăng nhập, không có dữ liệu cá nhân. Guest
    tải Kho 1 lần bằng GET /catalog/full rồi dùng endpoint này để
    lấy delta; mốc cho lần sau là `versions.catalog_version` trong
    response, không phải `now` hay đồng hồ client."""
    return await catalog.get_catalog_delta(since=since)


@router.get("/lookup/filters")
async def lookup_filters(
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Dữ liệu lọc Tra cứu: khóa, bài, trạng thái học."""
    courses = await catalog.list_courses(offset=0, limit=100)
    lessons = await catalog.list_all_lessons(offset=0, limit=1000)
    return {
        "courses": [
            {"id": str(c.id), "code": c.code, "name": c.name}
            for c in courses
        ],
        "lessons": [
            {
                "id": str(lesson.id),
                "course_id": str(lesson.course_id),
                "name": lesson.name,
                "lesson_number": lesson.lesson_number,
                "book_type": lesson.book_type,
            }
            for lesson in lessons
        ],
        "statuses": [
            {"value": "known", "label": "Đã thuộc"},
            {"value": "half", "label": "Thuộc một nửa"},
            {"value": "unknown", "label": "Chưa thuộc"},
            {"value": "forgotten", "label": "Đã quên"},
        ],
    }


@router.get("/courses", response_model=list[CourseOut])
async def list_courses(
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    catalog: CatalogService = Depends(get_catalog_service),
):
    return await catalog.list_courses(offset=offset, limit=limit)


@router.get("/courses/by-code/{code}", response_model=CourseOut)
async def get_course_by_code(
    code: Annotated[str, Path(max_length=10)],
    catalog: CatalogService = Depends(get_catalog_service),
):
    course = await catalog.get_course_by_code(code)
    if course is None:
        raise NotFoundError(f"không có khóa {code}")
    return course


@router.get("/courses/{course_id}", response_model=CourseOut)
async def get_course(
    course_id: UUID,
    catalog: CatalogService = Depends(get_catalog_service),
):
    course = await catalog.get_course(course_id)
    if course is None:
        raise NotFoundError(f"không có khóa {course_id}")
    return course


@router.get(
    "/courses/{course_id}/lessons", response_model=list[LessonOut]
)
async def list_lessons(
    course_id: UUID,
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    catalog: CatalogService = Depends(get_catalog_service),
):
    return await catalog.list_lessons(
        course_id, offset=offset, limit=limit
    )


@router.get("/lessons", response_model=list[LessonOut])
async def list_all_lessons(
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(1000, ge=1, le=2000),
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Mọi bài công khai mọi khóa — frontend nạp lại cả nhóm
    lessons khi version đổi; phục vụ từ RAM cache, mặc định
    limit 1000 để một lần gọi đủ cả nhóm (66 bài hiện tại)."""
    return await catalog.list_all_lessons(offset=offset, limit=limit)


@router.get("/lessons/{lesson_id}", response_model=LessonOut)
async def get_lesson(
    lesson_id: UUID,
    catalog: CatalogService = Depends(get_catalog_service),
):
    lesson = await catalog.get_lesson(lesson_id)
    if lesson is None:
        raise NotFoundError(f"không có bài {lesson_id}")
    return lesson


@router.get(
    "/lessons/{lesson_id}/words", response_model=list[WordOut]
)
async def list_words_in_lesson(
    lesson_id: UUID,
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    has_kanji: bool | None = None,
    catalog: CatalogService = Depends(get_catalog_service),
):
    words = await catalog.list_words_in_lesson(
        lesson_id, offset=0, limit=10000
    )
    if has_kanji is not None:
        import unicodedata

        def _has(word):
            form = unicodedata.normalize("NFC", word.written_form)
            return any("\u4e00" <= ch <= "\u9fff" for ch in form)

        words = [w for w in words if _has(w) == has_kanji]
    return words[offset : offset + limit]


@router.get(
    "/lessons/{lesson_id}/grammar",
    response_model=list[GrammarPointOut],
)
async def list_grammar_in_lesson(
    lesson_id: UUID,
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    catalog: CatalogService = Depends(get_catalog_service),
):
    return await catalog.list_grammar_in_lesson(
        lesson_id, offset=offset, limit=limit
    )


@router.get("/words/by-pair", response_model=WordOut)
async def find_word_by_pair(
    written_form: str = Query(..., min_length=1, max_length=100),
    reading: str = Query(..., min_length=1, max_length=100),
    catalog: CatalogService = Depends(get_catalog_service),
):
    word = await catalog.find_word_by_pair(written_form, reading)
    if word is None:
        raise NotFoundError(
            f"không có từ Kho ({written_form}, {reading})"
        )
    return word


@router.get("/words/{word_id}", response_model=WordOut)
async def get_word(
    word_id: UUID,
    catalog: CatalogService = Depends(get_catalog_service),
):
    word = await catalog.get_word(word_id)
    if word is None:
        raise NotFoundError(f"không có từ Kho {word_id}")
    return word


@router.get(
    "/words/{word_id}/occurrences",
    response_model=list[WordOccurrenceOut],
)
async def list_occurrences_of_word(
    word_id: UUID,
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    catalog: CatalogService = Depends(get_catalog_service),
):
    return await catalog.list_occurrences_of_word(
        word_id, offset=offset, limit=limit
    )


@router.get(
    "/words/{word_id}/characters",
    response_model=list[WordCharacterOut],
)
async def list_characters_of_word(
    word_id: UUID,
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    catalog: CatalogService = Depends(get_catalog_service),
):
    return await catalog.list_characters_of_word(
        word_id, offset=offset, limit=limit
    )


@router.get("/grammar")
async def list_grammar_by_course(
    course_id: UUID | None = None,
    lesson_id: UUID | None = None,
    q: str | None = Query(None, max_length=200),
    tag: str | None = Query(None, max_length=100),
    light: bool = False,
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Lọc/tìm ngữ pháp khóa/bài/nhãn + q; light=true thẻ nhẹ V28.

    Không khai ``response_model`` một schema cho cả hai nhánh:
    thẻ nhẹ thiếu ``usage``/``examples`` nên validate theo
    ``GrammarPointOut`` gây 500 (lỗi live 12/12). Mỗi nhánh tự
    validate + dump như ``/foundations``.
    """
    points = await catalog.list_grammar_by_course(
        course_id,
        lesson_id=lesson_id,
        query=q,
        tag=tag,
        offset=offset,
        limit=limit,
    )
    if light:
        return [
            GrammarPointListOut.model_validate(p).model_dump(mode="json")
            for p in points
        ]
    return [
        GrammarPointOut.model_validate(p).model_dump(mode="json")
        for p in points
    ]


@router.get("/grammar/tab", response_model=GrammarTabOut)
async def get_grammar_tab(
    user: User = Depends(get_current_user),
    states: StudyStateService = Depends(get_study_state_service),
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Đọc trạng thái tab Ngữ pháp + tải ngữ pháp khóa/bài đã lưu;
    chưa lưu trạng thái thì mặc định tất cả."""
    state = await states.get_state(user.id, "study")
    course_id = state.grammar_course_id if state else None
    lesson_id = state.grammar_lesson_id if state else None
    points = await catalog.list_grammar_by_course(
        course_id, lesson_id=lesson_id, limit=1000
    )
    return GrammarTabOut(
        grammar_course_id=course_id,
        grammar_lesson_id=lesson_id,
        grammar_points=points,
    )


@router.put("/grammar/tab", response_model=GrammarTabOut)
async def save_grammar_tab(
    body: GrammarTabStateIn,
    user: User = Depends(get_current_user),
    states: StudyStateService = Depends(get_study_state_service),
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Ghi trạng thái tab Ngữ pháp (khóa/bài đang lọc, null = tất
    cả) rồi trả danh sách ngữ pháp tương ứng."""
    await states.save_state(
        user.id,
        "study",
        grammar_course_id=body.grammar_course_id,
        grammar_lesson_id=body.grammar_lesson_id,
    )
    points = await catalog.list_grammar_by_course(
        body.grammar_course_id,
        lesson_id=body.grammar_lesson_id,
        limit=1000,
    )
    return GrammarTabOut(
        grammar_course_id=body.grammar_course_id,
        grammar_lesson_id=body.grammar_lesson_id,
        grammar_points=points,
    )


@router.post(
    "/kho/grammar", response_model=GrammarPointOut, status_code=201
)
@limiter.limit(KHO_WRITE_LIMIT, key_func=_sync_user_key)
async def create_grammar_point(
    request: Request,
    body: GrammarPointIn,
    claims: AccessClaims = Depends(require_admin),
    catalog: CatalogService = Depends(get_catalog_service),
    session: AsyncSession = Depends(get_session),
):
    """Admin tạo điểm ngữ pháp — course_id đồng bộ từ lesson_id."""
    row = await catalog.create_grammar_point(**body.model_dump())
    if getattr(row, "_kho_noop", False):
        return row
    await catalog.sync_cache_after_write()
    await record_audit(session, actor_id=claims.user_id, action='grammar.create', target_type='grammar_point', target_id=row.id, summary={'title': getattr(row,'title',None)})
    return row


@router.patch(
    "/kho/grammar/{grammar_point_id}",
    response_model=GrammarPointOut,
)
@limiter.limit(KHO_WRITE_LIMIT, key_func=_sync_user_key)
async def update_grammar_point(
    request: Request,
    grammar_point_id: Annotated[str, Path(max_length=38)],
    body: GrammarPointPatch,
    claims: AccessClaims = Depends(require_admin),
    catalog: CatalogService = Depends(get_catalog_service),
    session: AsyncSession = Depends(get_session),
):
    """Admin sửa điểm ngữ pháp — đổi bài thì course_id theo bài."""
    row = await catalog.update_grammar_point(
        grammar_point_id, **body.model_dump(exclude_unset=True)
    )
    if getattr(row, "_kho_noop", False):
        return row
    await catalog.sync_cache_after_write()
    await record_audit(session, actor_id=claims.user_id, action='grammar.update', target_type='grammar_point', target_id=row.id, summary={'title': getattr(row,'title',None), 'fields': sorted(body.model_dump(exclude_unset=True).keys())})
    return row


@router.delete(
    "/kho/grammar/{grammar_point_id}",
    response_model=GrammarPointOut,
)
@limiter.limit(KHO_WRITE_LIMIT, key_func=_sync_user_key)
async def delete_grammar_point(
    request: Request,
    grammar_point_id: Annotated[str, Path(max_length=38)],
    claims: AccessClaims = Depends(require_admin),
    catalog: CatalogService = Depends(get_catalog_service),
    session: AsyncSession = Depends(get_session),
):
    """Admin xóa mềm điểm ngữ pháp: is_deleted=True, khôi phục
    được qua PATCH với is_deleted=False."""
    row = await catalog.delete_grammar_point(grammar_point_id)
    await catalog.sync_cache_after_write()
    await record_audit(session, actor_id=claims.user_id, action='grammar.delete', target_type='grammar_point', target_id=row.id, summary={'title': getattr(row,'title',None)})
    return row


@router.get("/grammar/{grammar_point_id}", response_model=GrammarPointOut)
async def get_grammar_point(
    grammar_point_id: Annotated[str, Path(max_length=38)],
    catalog: CatalogService = Depends(get_catalog_service),
):
    point = await catalog.get_grammar_point(grammar_point_id)
    if point is None:
        raise NotFoundError(f"không có điểm ngữ pháp {grammar_point_id}")
    return point


@router.get("/kanji", response_model=list[KanjiOut])
async def list_kanji(
    response: Response,
    stroke_count: int | None = Query(None, ge=0, le=100),
    min_strokes: int | None = Query(None, ge=0, le=100),
    max_strokes: int | None = Query(None, ge=0, le=100),
    include_stroke_data: bool = False,
    limit: int | None = Query(None, ge=1, le=2000),
    offset: int = Query(0, ge=0, le=1000000),
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Chữ kanji công khai (on/kun/nghĩa/Hán-Việt), có phân trang.

    `limit`/`offset` cắt trang sau khi lọc số nét; tổng số chữ khớp
    lọc trả ở header `X-Total-Count` (kèm `X-Limit`/`X-Offset`).
    Không truyền `limit` thì trả toàn bộ như trước (tương thích
    client cũ cache + lọc/tìm phía client, §3.4).
    """
    # Audit đợt 5: stroke_data nặng theo từng chữ — kèm nét thì
    # kẹp tối đa 200 chữ/request (frontend tải danh sách không nét
    # limit 1000-2000, nét từng chữ qua /characters/{ch}).
    effective_limit = limit
    if include_stroke_data:
        effective_limit = min(limit or 200, 200)
    rows, total = await catalog.list_kanji_page(
        stroke_count=stroke_count,
        min_strokes=min_strokes,
        max_strokes=max_strokes,
        include_stroke_data=include_stroke_data,
        limit=effective_limit,
        offset=offset,
    )
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Offset"] = str(offset)
    response.headers["X-Limit"] = str(
        effective_limit if effective_limit is not None else total
    )
    return rows


@router.get("/characters", response_model=list[WrittenCharacterOut])
async def list_characters(
    # Literal thay pattern: pattern khong ap duoc len None sau
    # BeforeValidator (toan khoang trang -> khong loc).
    type: Annotated[
        Literal["kanji", "hiragana", "katakana"] | None,
        Query(),
        BeforeValidator(strip_optional_enum),
    ] = None,
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Ký tự viết theo loại; không truyền `type` thì trả tất cả các
    loại. `limit` mặc định 100 như trước — muốn tải hết 1 lần thì
    truyền `limit` lớn (tối đa 2000).
    """
    return await catalog.list_characters(
        type, offset=offset, limit=limit
    )


@router.get("/characters/{character}", response_model=WrittenCharacterOut)
async def get_character(
    character: Annotated[str, Path(max_length=10)],
    catalog: CatalogService = Depends(get_catalog_service),
):
    row = await catalog.get_character(character)
    if row is None:
        raise NotFoundError(f"không có ký tự {character}")
    return row


def _lesson_characters_etag(rows) -> str:
    """ETag yếu theo đúng nội dung nét của bài: catalog đổi chỗ khác
    thì etag giữ nguyên, frontend revalidate nhận 304 thay vì tải
    lại payload nét."""
    payload = [
        {
            "id": str(row.id),
            "character": row.character,
            "character_type": row.character_type,
            "stroke_data": row.stroke_data,
        }
        for row in rows
    ]
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return f'W/"lesson-chars-{digest}"'


@router.get(
    "/lessons/{lesson_id}/characters",
    response_model=list[WrittenCharacterOut],
)
async def list_characters_of_lesson(
    lesson_id: UUID,
    request: Request,
    response: Response,
    catalog: CatalogService = Depends(get_catalog_service),
):
    """Ký tự viết (kèm stroke_data) của MỘT bài — mỗi ký tự 1 lần.

    Frontend tải hết 1 lần khi chọn bài (anh dặn 10/12 15:53), lưu
    IndexedDB để tái sử dụng; ký tự dùng chung nhiều từ chỉ tải 1 lần.
    Công khai (dữ liệu Kho), không cần đăng nhập. Kèm ETag: version
    catalog lệch mà nét không đổi thì If-None-Match nhận 304.
    """
    rows = await catalog.list_characters_of_lesson(lesson_id)
    etag = _lesson_characters_etag(rows)
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
    if if_none_match_matches(request.headers.get("if-none-match"), etag):
        return Response(
            status_code=304,
            headers={
                "ETag": etag,
                "Cache-Control": "public, max-age=0, must-revalidate",
            },
        )
    return rows
