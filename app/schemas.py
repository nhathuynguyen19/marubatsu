"""Schema Pydantic cho HTTP API — Marubatsu (Phần 5).

Quy ước: response dùng ``from_attributes`` để serialize thẳng model
SQLAlchemy; request là model riêng, validate ở đây rồi mới đưa vào
service. Mọi thông báo lỗi nghiệp vụ là tiếng Việt (xem
``app/routers/deps.py`` — handler map ServiceError sang mã HTTP).
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, computed_field, ConfigDict, Field, field_validator

# Biên body Admin nội dung: khớp cột String trong models/content.py,
# Text/JSONB/list kẹp trần hợp lý để payload khổng lồ trả 422 thay vì
# lỗi cột 500 / dump JSONB (tiếp nối #734/#735/#739).
_Tag = Annotated[str, Field(max_length=100)]
_GrammarId = Annotated[str, Field(max_length=38)]
_SortOrder = Annotated[int, Field(ge=-100000, le=100000)]


def _check_examples_size(value):
    if value is not None and len(json.dumps(value, ensure_ascii=False)) > 100000:
        raise ValueError("examples quá lớn")
    return value


# Checkpoint trạng thái học thật chỉ vài KB (khóa/bài/từ/vị trí, bài
# đã chọn, deck mode/filter, session requeue, guide/minimal flags).
# Trần rộng 128k ký tự serialize: đường PUT lưu trạng thái không nằm
# trong payload guard 2MB của /sync + /feedback nên dict khổng lồ
# phải 422 ở schema thay vì đi thẳng xuống cột JSONB.
_CHECKPOINT_MAX_CHARS = 131072


def _check_checkpoint_size(value):
    if (
        value is not None
        and len(json.dumps(value, ensure_ascii=False))
        > _CHECKPOINT_MAX_CHARS
    ):
        raise ValueError("checkpoint quá lớn")
    return value


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# -- Catalog ------------------------------------------------------------


class CourseOut(_Out):
    id: UUID
    code: str
    # Slim A (giải pháp 1): bỏ `course_id` (mã Minato) — không endpoint
    # nào và không chỗ nào ở frontend dùng trường này (chỉ dùng `code`
    # riêng và `lesson.course_id` là FK UUID). Giữ `code`.
    name: str


class LessonOut(_Out):
    id: UUID
    course_id: UUID
    name: str
    lesson_number: int
    book_type: str
    url: str | None = None


class WordOut(_Out):
    id: UUID
    lesson_id: UUID
    written_form: str
    reading: str
    meaning: str | None = None
    dictionary_form: str | None = None
    dictionary_reading: str | None = None
    part_of_speech: str | None = None
    aliases: str | None = None
    variant_meanings: str | None = None
    # Slim A (giải pháp 1): bỏ `created_at` + `edited_at` — chỉ Lookup
    # dùng 2 trường này (nối vào chuỗi/dấu vân ở lookup/index.html:627),
    # không hiển thị, không ai tìm theo timestamp; bỏ khỏi payload thì
    # chuỗi/dấu vân mất thành phần mốc thời gian nhưng vẫn bắt được mọi
    # thay đổi có nghĩa (id/nội dung). Client so version bằng trường
    # `versions`, không dùng `edited_at`.


class WordOccurrenceOut(_Out):
    # Slim A (giải pháp 1): bỏ `id` — không endpoint admin/xóa nào lấy
    # occurrence `id` từ payload; frontend chỉ dùng `o.id` ở detector
    # nhiễm cache (lookup/index.html:762) kiểm tra tiền tố `occ:` do
    # client tự tạo, occurrence thật không bao giờ có tiền tố này.
    lesson_id: UUID
    word_id: UUID


class GrammarExampleIn(BaseModel):
    sentence_jp: str = Field(max_length=2000)
    reading: str | None = Field(default=None, max_length=2000)
    meaning_vi: str | None = Field(default=None, max_length=2000)
    sort_order: _SortOrder = 0


class GrammarExampleOut(_Out):
    sentence_jp: str
    reading: str | None = None
    meaning_vi: str | None = None
    sort_order: int = 0


class GrammarPointListOut(_Out):
    """Thẻ nhẹ V28: không usage/examples đầy đủ."""

    id: str
    lesson_id: UUID
    course_id: UUID | None = None
    title: str
    pattern: str
    meaning_vi: str | None = None
    formula: str | None = None
    tags: list[str] = []
    sort_order: int = 0
    edited_at: datetime | None = None

    @field_validator("sort_order", mode="before")
    @classmethod
    def _sort_order_none(cls, value):
        return 0 if value is None else value


class GrammarPointOut(_Out):
    id: str
    lesson_id: UUID
    course_id: UUID | None = None
    title: str
    pattern: str
    usage: str
    examples: dict | list
    url: str | None = None
    canonical_point_id: str | None = None
    meaning_vi: str | None = None
    formula: str | None = None
    notes: str | None = None
    sort_order: int = 0
    search_keywords: str | None = None
    source_id: UUID | None = None
    source_title: str | None = None
    tags: list[str] = []
    examples_list: list[GrammarExampleOut] = []
    relation_ids: list[str] = []
    foundation_ids: list[UUID] = []
    is_deleted: bool = False
    edited_at: datetime | None = None

    @field_validator("sort_order", "is_deleted", mode="before")
    @classmethod
    def _sort_order_none(cls, value, info):
        if value is None:
            return False if info.field_name == "is_deleted" else 0
        return value


class GrammarPointIn(BaseModel):
    """Admin tạo điểm ngữ pháp — course_id suy từ lesson, client
    gửi course_id lệch bài sẽ bị từ chối để giữ đồng bộ."""

    lesson_id: UUID
    course_id: UUID | None = None
    title: str = Field(max_length=250)
    pattern: str = Field(max_length=500)
    usage: str = Field(max_length=20000)
    examples: dict | list
    url: str | None = Field(default=None, max_length=2048)
    canonical_point_id: str | None = Field(default=None, max_length=38)
    meaning_vi: str | None = Field(default=None, max_length=10000)
    formula: str | None = Field(default=None, max_length=10000)
    notes: str | None = Field(default=None, max_length=10000)
    sort_order: _SortOrder = 0
    search_keywords: str | None = Field(default=None, max_length=10000)
    source_title: str | None = Field(default=None, max_length=250)
    source_url: str | None = Field(default=None, max_length=2048)
    tags: list[_Tag] | None = Field(default=None, max_length=50)
    examples_list: list[GrammarExampleIn] | None = Field(
        default=None, max_length=100
    )
    relation_ids: list[_GrammarId] | None = Field(default=None, max_length=100)
    foundation_ids: list[UUID] | None = Field(default=None, max_length=100)

    _examples_size = field_validator("examples")(
        classmethod(lambda cls, v: _check_examples_size(v))
    )


class GrammarPointPatch(BaseModel):
    """Admin sửa điểm ngữ pháp — đổi lesson_id thì course_id tự
    đồng bộ theo bài mới. `is_deleted=False` khôi phục điểm đã
    xóa mềm qua DELETE."""

    lesson_id: UUID | None = None
    course_id: UUID | None = None
    title: str | None = Field(default=None, max_length=250)
    pattern: str | None = Field(default=None, max_length=500)
    usage: str | None = Field(default=None, max_length=20000)
    examples: dict | list | None = None
    url: str | None = Field(default=None, max_length=2048)
    canonical_point_id: str | None = Field(default=None, max_length=38)
    meaning_vi: str | None = Field(default=None, max_length=10000)
    formula: str | None = Field(default=None, max_length=10000)
    notes: str | None = Field(default=None, max_length=10000)
    sort_order: _SortOrder | None = None
    search_keywords: str | None = Field(default=None, max_length=10000)
    source_title: str | None = Field(default=None, max_length=250)
    source_url: str | None = Field(default=None, max_length=2048)
    tags: list[_Tag] | None = Field(default=None, max_length=50)
    examples_list: list[GrammarExampleIn] | None = Field(
        default=None, max_length=100
    )
    relation_ids: list[_GrammarId] | None = Field(default=None, max_length=100)
    foundation_ids: list[UUID] | None = Field(default=None, max_length=100)
    is_deleted: bool | None = None

    _examples_size = field_validator("examples")(
        classmethod(lambda cls, v: _check_examples_size(v))
    )


class GrammarTabStateIn(BaseModel):
    """Trạng thái tab Ngữ pháp V17: khóa/bài đang lọc, null = tất cả."""

    grammar_course_id: UUID | None = None
    grammar_lesson_id: UUID | None = None


class GrammarTabOut(BaseModel):
    """Tab Ngữ pháp: trạng thái đã lưu + danh sách theo khóa/bài,
    chưa lưu trạng thái thì mặc định tất cả."""

    grammar_course_id: UUID | None = None
    grammar_lesson_id: UUID | None = None
    grammar_points: list[GrammarPointOut] = []


class ChangeUsernameIn(BaseModel):
    # Biên khớp cột DB username String(30).
    username: str = Field(max_length=30)


class ChangeDisplayNameIn(BaseModel):
    # Ten hien thi (user.name, toi da 100 ky tu o DB): khong duy
    # nhat, khong cooldown nhu username; rong/None = xoa ve NULL.
    name: str | None = Field(default=None, max_length=100)


class SidebarStateIn(BaseModel):
    sidebar_is_collapsed: bool


class SidebarStateOut(BaseModel):
    sidebar_is_collapsed: bool = False
    username_changed_at: datetime | None = None
    tour_seen: bool = False

    @field_validator("tour_seen", mode="before")
    @classmethod
    def _tour_seen_none_is_false(cls, value: object) -> object:
        # Object chưa flush/refresh (hoặc dữ liệu cũ) có thể giữ
        # tour_seen=None dù cột DB NOT NULL default false; coi như
        # chưa xem tour thay vì vỡ response.
        return False if value is None else value


class RankingEntryOut(BaseModel):
    rank: int
    username: str
    name: str | None = None
    words: int = 0
    times: int = 0
    points: int = 0
    study_days: int = 0
    updated_at: datetime | None = None
    avatar_url: str | None = None
    is_me: bool = False


class RankingPublicIn(BaseModel):
    ranking_public: bool


class RankingMeExtraOut(BaseModel):
    league: int = 0
    league_name: str = "Đồng"
    goal_done: int = 0
    goal_target: int = 20
    goal_points: int = 15
    points_to_next_rank: int = 0
    ranking_public: bool | None = None


class RankingOut(BaseModel):
    period: str = "week"
    entries: list[RankingEntryOut] = []
    me: RankingEntryOut | None = None
    me_extra: RankingMeExtraOut | None = None
    # True khi chính mình đã ẩn: entries không chứa mình, me chỉ
    # là điểm/hạng tham chiếu riêng để UI hiện rõ trạng thái ẩn.
    me_hidden: bool = False


class RankingAllOut(BaseModel):
    """Cả ba kỳ trong một request (Chủ tịch chốt 13/12): trang xếp
    hạng tải một lần khi mở, chuyển kỳ dùng dữ liệu đã tải."""

    week: RankingOut
    month: RankingOut
    lifetime: RankingOut


def _clean_foundation_level(value):
    # Service strip + upper level (a1 -> A1, toan khoang trang ->
    # None) va loc doc cung vay (#823); schema Literal chan 422
    # truoc khi toi service neu khong chuan hoa cung dang o day.
    # Khoang trang ben trong/fullwidth/sai that van loi Literal.
    if isinstance(value, str):
        return value.strip().upper() or None
    return value


def strip_enum(value):
    # Enum feedback/role/level da strip o duong ghi/schema
    # (#826/#830/#832); enum Hoc/dong bo con Literal nguyen van nen
    # " good "/" known "/" merge " bi 422 truoc service, rieng sync
    # mot dong thua khoang trang hong ca lo push; enum query
    # period/type con pattern nguyen van o router cung dung ham
    # nay qua BeforeValidator. Chi strip hai dau:
    # hoa thuong/khoang trang ben trong/fullwidth/sai that van loi.
    if isinstance(value, str):
        return value.strip()
    return value


def strip_optional_enum(value):
    # Truong tuy chon (write_mode, sync grade, type ky tu viet)
    # toan khoang trang
    # coi nhu khong gui -> None, nhu level kien thuc nen (#832).
    if isinstance(value, str):
        return value.strip() or None
    return value


class FoundationIn(BaseModel):
    """Admin tạo kiến thức nền mới trong Kho (đủ trường V27)."""

    topic: str = Field(max_length=100)
    content: str = Field(max_length=50000)
    example: str | None = Field(default=None, max_length=10000)
    group_name: str | None = Field(default=None, max_length=100)
    slug: str | None = Field(default=None, max_length=120)
    summary: str | None = Field(default=None, max_length=10000)
    tags: list[_Tag] = Field(default=[], max_length=50)
    level: Literal["A1", "A2"] | None = None
    sort_order: _SortOrder = 0
    search_keywords: str | None = Field(default=None, max_length=10000)

    _level_clean = field_validator("level", mode="before")(
        classmethod(lambda cls, v: _clean_foundation_level(v))
    )


class FoundationUpdateIn(BaseModel):
    """Admin sửa kiến thức nền trong Kho (chỉ sửa trường được gửi
    lên — trường nào không gửi thì giữ nguyên). `is_deleted=False`
    để khôi phục mục đã xóa mềm; `example` rỗng thì xóa ví dụ."""

    topic: str | None = Field(default=None, max_length=100)
    content: str | None = Field(default=None, max_length=50000)
    example: str | None = Field(default=None, max_length=10000)
    group_name: str | None = Field(default=None, max_length=100)
    slug: str | None = Field(default=None, max_length=120)
    summary: str | None = Field(default=None, max_length=10000)
    tags: list[_Tag] | None = Field(default=None, max_length=50)
    level: Literal["A1", "A2"] | None = None
    sort_order: _SortOrder | None = None
    search_keywords: str | None = Field(default=None, max_length=10000)
    is_deleted: bool | None = None

    _level_clean = field_validator("level", mode="before")(
        classmethod(lambda cls, v: _clean_foundation_level(v))
    )


class FoundationOut(_Out):
    id: UUID
    topic: str
    group_name: str | None = None
    slug: str | None = None
    summary: str | None = None
    tags: list[str] = []
    level: str | None = None
    sort_order: int = 0
    search_keywords: str | None = None
    content: str
    example: str | None = None
    is_deleted: bool = False
    edited_at: datetime | None = None

    @field_validator("tags", "sort_order", mode="before")
    @classmethod
    def _none_to_default(cls, v, info):
        if v is None:
            return [] if info.field_name == "tags" else 0
        return v


class FoundationListOut(_Out):
    """Thẻ list nhẹ V27 — không content/example, có search_keywords
    để UI tìm/lọc phía client trên thẻ nhẹ (PR262)."""

    id: UUID
    topic: str
    group_name: str | None = None
    slug: str | None = None
    summary: str | None = None
    tags: list[str] = []
    level: str | None = None
    sort_order: int = 0
    search_keywords: str | None = None
    edited_at: datetime | None = None

    @field_validator("tags", "sort_order", mode="before")
    @classmethod
    def _none_to_default(cls, v, info):
        if v is None:
            return [] if info.field_name == "tags" else 0
        return v


class WrittenCharacterOut(_Out):
    id: UUID
    character: str
    character_type: str
    stroke_data: dict


class KanjiOut(_Out):
    """Một chữ kanji trong bảng `kanji` — GET /catalog/kanji trả danh
    sách đầy đủ để frontend cache + lọc/tìm phía client."""

    id: UUID
    character: str
    on_reading: str | None = None
    kun_reading: str | None = None
    meaning: str | None = None
    han_viet: str | None = None
    han_viet_meaning: str | None = None
    stroke_data: dict | None = None
    stroke_count_value: int = Field(default=0, exclude=True)
    # Khóa/bài đầu tiên kanji xuất hiện, hiện ở tab Kanji.
    course: str | None = None
    course_id: UUID | None = None
    lesson_name: str | None = None
    lesson_id: UUID | None = None

    @computed_field
    @property
    def strokes(self) -> list[str]:
        """Danh sách path nét theo thứ tự vẽ."""
        if isinstance(self.stroke_data, dict):
            return list(self.stroke_data.get("p") or [])
        return []

    @computed_field
    @property
    def stroke_count(self) -> int:
        """Số nét kanji suy từ stroke_data.p."""
        if isinstance(self.stroke_data, dict) and self.stroke_data.get("p"):
            return len(self.stroke_data.get("p") or [])
        return self.stroke_count_value


class WordCharacterOut(_Out):
    word_id: UUID
    character_id: UUID
    position_in_word: int


T = TypeVar("T")


class PageOut(BaseModel, Generic[T]):
    """Envelope phân trang cho danh sách Admin (đã chốt với Giám đốc):
    `{items, total, limit, offset}`. Không truyền limit thì trả tất
    cả — khi đó `limit` là null."""

    items: list[T]
    total: int
    limit: int | None = None
    offset: int = 0


# -- Words --------------------------------------------------------------


class CustomWordOut(_Out):
    id: UUID
    user_id: UUID
    lesson_id: UUID
    # (A) Đ16 điểm 5: id từ Kho khi dòng custom là link riêng của user.
    # None = từ tự tạo thuần (không link). FE hiện link từ trường này.
    word_id: UUID | None = None
    written_form: str
    reading: str
    meaning: str | None = None
    source_course: str | None = None
    source_course_id: UUID | None = None
    source_lesson_name: str | None = None
    source_lesson_id: UUID | None = None
    source_book_type: str | None = None
    # Slim A (giải pháp 1): bỏ `created_at` + `edited_at` — theo câu trả
    # lời (c) của Giám đốc: Slim A bỏ 2 trường ở CẢ từ Kho + từ tự tạo
    # (cả 2). Dấu vân customFingerprint vẫn bắt được mọi thay đổi có
    # nghĩa, chỉ mất khả năng bắt thay đổi chỉ mốc thời gian (no-op).


class CustomWordDuplicateOut(BaseModel):
    old_custom_word: CustomWordOut
    new_written_form: str
    new_reading: str
    new_meaning: str | None = None
    new_lesson_id: UUID


class CustomWordResultOut(BaseModel):
    kind: str
    custom_word: CustomWordOut | None = None
    word: WordOut | None = None
    occurrence: WordOccurrenceOut | None = None
    duplicate: CustomWordDuplicateOut | None = None


class HardDeleteWordImpactOut(BaseModel):
    word_id: UUID
    written_form: str
    custom_links: int
    study_states: int
    checkpoint_states: int
    word_kanji: int
    word_characters: int
    occurrences: int
    progress_rows: int
    progress_users: int


class ElectionResultOut(BaseModel):
    kind: str
    word_id: UUID
    new_lesson_id: UUID | None = None


class CustomWordIn(BaseModel):
    lesson_id: UUID
    # Biên khớp cột DB String(50)/(50)/(200): dài hơn trả 422 ở
    # schema thay vì lỗi cột 500 ở DB.
    written_form: str = Field(max_length=50)
    reading: str = Field(max_length=50)
    meaning: str | None = Field(default=None, max_length=200)
    # Enum lua chon trung tu tu tao: truoc khai str tu do, service
    # so =="keep"/=="new" nen " keep "/chuoi rac roi xuong nhanh
    # replace (doi nghia, gop tien do, xoa han tu dang sua) thay vi
    # 422. Literal + strip nhu enum #835; tuy chon toan khoang
    # trang -> None (chua chon), sai that chan truoc mutation.
    custom_duplicate_choice: Literal["keep", "replace"] | None = None
    meaning_choice: Literal["new", "old"] = "new"

    _choice_clean = field_validator(
        "custom_duplicate_choice", mode="before"
    )(classmethod(lambda cls, v: strip_optional_enum(v)))
    _meaning_choice_clean = field_validator(
        "meaning_choice", mode="before"
    )(classmethod(lambda cls, v: strip_enum(v)))


class CustomWordUpdateIn(BaseModel):
    written_form: str = Field(max_length=50)
    reading: str = Field(max_length=50)
    meaning: str | None = Field(default=None, max_length=200)
    # Enum lua chon trung tu tu tao: truoc khai str tu do, service
    # so =="keep"/=="new" nen " keep "/chuoi rac roi xuong nhanh
    # replace (doi nghia, gop tien do, xoa han tu dang sua) thay vi
    # 422. Literal + strip nhu enum #835; tuy chon toan khoang
    # trang -> None (chua chon), sai that chan truoc mutation.
    custom_duplicate_choice: Literal["keep", "replace"] | None = None
    meaning_choice: Literal["new", "old"] = "new"

    _choice_clean = field_validator(
        "custom_duplicate_choice", mode="before"
    )(classmethod(lambda cls, v: strip_optional_enum(v)))
    _meaning_choice_clean = field_validator(
        "meaning_choice", mode="before"
    )(classmethod(lambda cls, v: strip_enum(v)))


class UpdateKhoWordIn(BaseModel):
    written_form: str = Field(max_length=50)
    reading: str = Field(max_length=50)
    meaning: str | None = Field(default=None, max_length=200)
    dictionary_form: str | None = Field(default=None, max_length=50)
    dictionary_reading: str | None = Field(default=None, max_length=50)
    part_of_speech: str | None = Field(default=None, max_length=20)
    aliases: str | None = Field(default=None, max_length=500)


# -- Study --------------------------------------------------------------


class LearningProgressOut(_Out):
    id: UUID
    # Slim A (giải pháp 1): bỏ `user_id` — dòng progress trong
    # full/delta luôn là của chính user đang đăng nhập nên `user_id`
    # thừa (frontend chỉ dùng `.user_id` ở user object từ `/auth/me`,
    # không phải ở dòng progress).
    word_id: UUID | None = None
    custom_word_id: UUID | None = None
    mastery_level: str
    last_marked_at: datetime
    reps: int
    difficulty: float | None = None
    stability: float | None = None
    ever_known: bool
    updated_at: datetime | None = None


class GradeWordIn(BaseModel):
    word_id: UUID
    grade: Literal["again", "hard", "good"]
    difficulty: float = Field(ge=1, le=10, allow_inf_nan=False)
    stability: float = Field(gt=0, le=36500, allow_inf_nan=False)
    # Offline queue tự sinh; gửi lại cùng id không cộng điểm trùng.
    client_event_id: str | None = Field(default=None, max_length=100)
    # Nguồn chấm cho lịch sử: thẻ học hoặc modal mini Tra cứu.
    source: Literal["study_card", "lookup_mini_modal"] = "study_card"

    _grade_clean = field_validator("grade", mode="before")(
        classmethod(lambda cls, v: strip_enum(v))
    )
    _source_clean = field_validator("source", mode="before")(
        classmethod(lambda cls, v: strip_enum(v))
    )


class GradeCustomWordIn(BaseModel):
    custom_word_id: UUID
    grade: Literal["again", "hard", "good"]
    difficulty: float = Field(ge=1, le=10, allow_inf_nan=False)
    stability: float = Field(gt=0, le=36500, allow_inf_nan=False)
    client_event_id: str | None = Field(default=None, max_length=100)
    source: Literal["study_card", "lookup_mini_modal"] = "study_card"

    _grade_clean = field_validator("grade", mode="before")(
        classmethod(lambda cls, v: strip_enum(v))
    )
    _source_clean = field_validator("source", mode="before")(
        classmethod(lambda cls, v: strip_enum(v))
    )


class GradeHistoryOut(_Out):
    """Một dòng lịch sử chấm của chính user (lưu hết)."""

    id: UUID
    word_id: UUID | None = None
    custom_word_id: UUID | None = None
    written_form_snapshot: str
    reading_snapshot: str
    grade: str
    mastery_before: str | None = None
    mastery_after: str
    difficulty_before: float | None = None
    difficulty_after: float | None = None
    stability_before: float | None = None
    stability_after: float | None = None
    reps_before: int | None = None
    reps_after: int
    source: str
    client_event_id: str | None = None
    graded_at: datetime
    anchor_at: datetime | None = None
    created_at: datetime | None = None


class UserStudyStateOut(_Out):
    user_id: UUID
    scope_key: str
    current_word_id: UUID | None = None
    current_course_id: UUID | None = None
    current_lesson_id: UUID | None = None
    grammar_course_id: UUID | None = None
    grammar_lesson_id: UUID | None = None
    sidebar_is_collapsed: bool | None = None
    guide_seen: bool | None = None
    selected_lesson_ids: list[UUID] | None = None
    checkpoint: dict | None = None
    write_mode: str | None = None
    sound_on: bool | None = None
    sound_volume: float | None = None
    updated_at: datetime | None = None


class SaveStateIn(BaseModel):
    current_word_id: UUID | None = None
    current_course_id: UUID | None = None
    current_lesson_id: UUID | None = None
    grammar_course_id: UUID | None = None
    grammar_lesson_id: UUID | None = None
    sidebar_is_collapsed: bool | None = None
    guide_seen: bool | None = None
    selected_lesson_ids: list[UUID] | None = Field(
        default=None, max_length=500
    )
    checkpoint: dict | None = None
    write_mode: Literal["guide", "free"] | None = None
    sound_on: bool | None = None
    sound_volume: float | None = Field(
        default=None, ge=0, le=1, allow_inf_nan=False
    )

    _checkpoint_size = field_validator("checkpoint")(
        classmethod(lambda cls, v: _check_checkpoint_size(v))
    )

    _write_mode_clean = field_validator("write_mode", mode="before")(
        classmethod(lambda cls, v: strip_optional_enum(v))
    )


# -- Sync ---------------------------------------------------------------


class DeltaOut(BaseModel):
    since: datetime
    now: datetime
    courses: list[CourseOut] = []
    lessons: list[LessonOut] = []
    words: list[WordOut] = []
    deleted_word_ids: list[UUID] = []
    custom_words: list[CustomWordOut] = []
    deleted_custom_word_ids: list[UUID] = []
    progress: list[LearningProgressOut] = []
    grammar_points: list[GrammarPointOut] = []
    deleted_grammar_point_ids: list[str] = []
    occurrences: list[WordOccurrenceOut] = []
    versions: CatalogVersionsOut | None = None
    study_states: list[UserStudyStateOut] = []


class GroupVersionOut(_Out):
    """Version + số lượng của một nhóm Kho (cache-delta, V5)."""

    version: datetime
    count: int


class CatalogVersionsOut(_Out):
    """Version 8 nhóm Kho + mốc chung `catalog_version` — client lấy
    mốc này làm `last_sync` cho lần delta sau, KHÔNG dùng `now`.

    V11 (Q8): thêm 2 nhóm kanji + foundations (timestamp-max,
    `edited_at` từ migration V11).

    V12 (khuyến nghị (ii)): thêm nhóm written_characters
    (timestamp-max, `edited_at` từ migration V12)."""

    catalog_version: datetime
    courses: GroupVersionOut
    lessons: GroupVersionOut
    words: GroupVersionOut
    occurrences: GroupVersionOut
    grammar_points: GroupVersionOut
    kanji: GroupVersionOut
    foundations: GroupVersionOut
    written_characters: GroupVersionOut


class SyncVersionOut(BaseModel):
    """GET /sync/version (công khai): kiểm tra nhẹ version Kho trước
    khi lấy delta. `now` chỉ để tham khảo, không làm mốc đồng bộ."""

    now: datetime
    catalog_version: datetime
    courses: GroupVersionOut
    lessons: GroupVersionOut
    words: GroupVersionOut
    occurrences: GroupVersionOut
    grammar_points: GroupVersionOut
    kanji: GroupVersionOut
    foundations: GroupVersionOut
    written_characters: GroupVersionOut


class CatalogDeltaOut(BaseModel):
    """GET /catalog/delta (công khai): phần thay đổi của Kho kể từ
    `since` — không dữ liệu user, không cần đăng nhập."""

    since: datetime
    now: datetime
    courses: list[CourseOut] = []
    lessons: list[LessonOut] = []
    words: list[WordOut] = []
    deleted_word_ids: list[UUID] = []
    grammar_points: list[GrammarPointOut] = []
    deleted_grammar_point_ids: list[str] = []
    occurrences: list[WordOccurrenceOut] = []
    versions: CatalogVersionsOut | None = None


class FullCatalogOut(BaseModel):
    courses: list[CourseOut] = []
    lessons: list[LessonOut] = []
    words: list[WordOut] = []
    occurrences: list[WordOccurrenceOut] = []
    grammar_points: list[GrammarPointOut] = []
    custom_words: list[CustomWordOut] = []
    progress: list[LearningProgressOut] = []
    study_states: list[UserStudyStateOut] = []
    versions: CatalogVersionsOut | None = None


class SyncPushProgressIn(BaseModel):
    """1 dòng tiến độ từ cache client đẩy lên (POST /sync/push).

    Đúng một trong hai: word_id (từ Kho) hoặc custom_word_id (từ tự
    tạo của chính user). last_marked_at là mốc gộp — bắt buộc vì
    server giữ bản mới hơn theo mốc này.
    """

    word_id: UUID | None = None
    custom_word_id: UUID | None = None
    mastery_level: Literal["known", "half", "unknown", "forgotten"]
    last_marked_at: datetime
    reps: int = Field(default=0, ge=0, le=100000)
    difficulty: float | None = Field(
        default=None, ge=0, le=10, allow_inf_nan=False
    )
    stability: float | None = Field(
        default=None, ge=0, le=36500, allow_inf_nan=False
    )
    ever_known: bool = False
    # Hàng đợi chấm local (chốt 13/12): grade + client_event_id để
    # server tính điểm ranking đúng một lần khi sync; thiếu thì
    # chỉ gộp tiến độ, không điểm (sync thường/custom vẫn 0 điểm).
    grade: Literal["again", "hard", "good"] | None = None
    client_event_id: str | None = Field(default=None, max_length=100)
    # Nguồn chấm thật (thẻ học / modal mini Tra cứu) để lịch sử chấm
    # ghi đúng nguồn; thiếu thì server ghi "sync" như cũ.
    source: Literal["study_card", "lookup_mini_modal"] | None = None
    # Mốc chấm thật khi Thuộc lặp trước hạn giữ nguyên last_marked_at
    # (không kéo dài lịch ôn) — lịch sử chấm ghi mốc này.
    graded_at: datetime | None = None

    _mastery_clean = field_validator("mastery_level", mode="before")(
        classmethod(lambda cls, v: strip_enum(v))
    )
    _grade_clean = field_validator("grade", mode="before")(
        classmethod(lambda cls, v: strip_optional_enum(v))
    )
    _source_clean = field_validator("source", mode="before")(
        classmethod(lambda cls, v: strip_optional_enum(v))
    )


class SyncPushStateIn(BaseModel):
    """1 trạng thái học từ cache client đẩy lên (POST /sync/push).

    updated_at là mốc gộp — bắt buộc vì server giữ bản mới hơn theo
    mốc này. Các trường khác theo đúng SaveStateIn.
    """

    scope_key: str = Field(max_length=100)
    current_word_id: UUID | None = None
    current_course_id: UUID | None = None
    current_lesson_id: UUID | None = None
    grammar_course_id: UUID | None = None
    grammar_lesson_id: UUID | None = None
    sidebar_is_collapsed: bool | None = None
    guide_seen: bool | None = None
    selected_lesson_ids: list[UUID] | None = Field(
        default=None, max_length=500
    )
    checkpoint: dict | None = None
    write_mode: Literal["guide", "free"] | None = None
    sound_on: bool | None = None
    sound_volume: float | None = Field(
        default=None, ge=0, le=1, allow_inf_nan=False
    )
    updated_at: datetime

    _checkpoint_size = field_validator("checkpoint")(
        classmethod(lambda cls, v: _check_checkpoint_size(v))
    )

    _write_mode_clean = field_validator("write_mode", mode="before")(
        classmethod(lambda cls, v: strip_optional_enum(v))
    )


class SyncPushCustomWordIn(BaseModel):
    """Từ bổ sung local của khách đẩy lên khi đăng nhập đồng bộ."""

    client_id: UUID
    lesson_id: UUID
    written_form: str = Field(max_length=50)
    reading: str = Field(max_length=50)
    meaning: str | None = Field(default=None, max_length=200)


class GradeRollbackIn(BaseModel):
    word_id: UUID | None = None
    custom_word_id: UUID | None = None
    expected_client_event_id: str | None = Field(
        default=None, max_length=100)
    rollback_event_id: str = Field(min_length=1, max_length=100)


class GradeRollbackOut(BaseModel):
    progress: LearningProgressOut | None = None


class SyncPushRollbackIn(BaseModel):
    word_id: UUID | None = None
    custom_word_id: UUID | None = None
    expected_client_event_id: str | None = Field(
        default=None, max_length=100)
    rollback_event_id: str = Field(min_length=1, max_length=100)


class SyncPushIn(BaseModel):
    """Body POST /sync/push — toàn bộ tiến độ + trạng thái trong cache
    client đẩy lên server theo lô để gộp.

    `mode="newer_wins"` (mặc định): luật mới-hơn-thắng toàn dòng.
    `mode="merge"` (Q4, §6.4.1): tiến độ gộp theo từng trường, chỉ
    dùng cho lần đồng bộ lúc đăng nhập qua modal.
    """

    progress: list[SyncPushProgressIn] = Field(
        default=[], max_length=3000
    )
    states: list[SyncPushStateIn] = Field(default=[], max_length=100)
    custom_words: list[SyncPushCustomWordIn] = Field(
        default=[], max_length=1000
    )
    mode: Literal["newer_wins", "merge"] = "newer_wins"
    # Pull hai may (15/12): client slim gui watermark da pull; server
    # tra kem progress/state/custom thay doi tu moc nay (may khac).
    # Client cu khong gui -> giu hanh vi slim cu (chi phan vua push).
    pull_since: datetime | None = None
    rollbacks: list[SyncPushRollbackIn] = Field(
        default=[], max_length=1000)

    _mode_clean = field_validator("mode", mode="before")(
        classmethod(lambda cls, v: strip_enum(v))
    )


class SyncPushSlimOut(BaseModel):
    """Response gọn POST /sync/push?slim=1 (chốt 13/12): chỉ phần
    đã gộp/thay đổi, KHÔNG catalog Kho. Client sync thường xin slim;
    client cũ không xin vẫn nhận FullCatalogOut như cũ."""

    progress: list[LearningProgressOut] = []
    study_states: list[UserStudyStateOut] = []
    custom_words: list[CustomWordOut] = []
    deleted_custom_word_ids: list[UUID] = []
    versions: CatalogVersionsOut | None = None
    # Watermark moi cho lan pull sau; client chi luu sau khi ap xong.
    server_now: datetime | None = None
    # Tong progress server: client heal cache local thieu muc cu.
    progress_total: int | None = None


class PublicCatalogOut(BaseModel):
    """Toàn bộ Kho công khai (GET /catalog/full) — không dữ liệu cá
    nhân, trình duyệt tải 1 lần khi mở trang để tra cứu/lọc/ngữ pháp
    trong cache (§1.1)."""

    courses: list[CourseOut] = []
    lessons: list[LessonOut] = []
    words: list[WordOut] = []
    occurrences: list[WordOccurrenceOut] = []
    grammar_points: list[GrammarPointOut] = []


# -- Auth ---------------------------------------------------------------
    versions: CatalogVersionsOut | None = None



class RegisterIn(BaseModel):
    # Chủ tịch giao 11/12: đăng ký nhập username + email + mật
    # khẩu; tên hiển thị không bắt buộc (name NULL, đổi sau).
    # Biên khớp cột DB: username String(30), email String(254),
    # name String(100); captcha là payload base64 ALTCHA.
    username: str = Field(max_length=30)
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=72)  # luật service: tối đa 72 byte
    name: str | None = Field(default=None, max_length=100)
    captcha: str = Field(max_length=4096)  # payload base64 ALTCHA
    # Audit pháp lý (lỗi đỏ): đăng ký bắt buộc có cờ đồng ý — thiếu
    # hoặc False thì 422. policy_version là phiên bản chính sách mà
    # form đã hiển thị cho user; không gửi thì server dùng bản hiện
    # tại (CURRENT_POLICY_VERSION trong app/services/auth.py).
    consent: bool
    policy_version: str | None = Field(default=None, max_length=50)

    @field_validator("consent")
    @classmethod
    def _consent_must_be_true(cls, v: bool) -> bool:
        if v is not True:
            raise ValueError(
                "Bạn phải đồng ý Điều khoản sử dụng và Chính sách "
                "bảo mật để đăng ký."
            )
        return v


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    # Trần rộng chống payload khổng lồ vào bcrypt; mật khẩu cũ dài
    # hơn luật mới vẫn đăng nhập được (login không kiểm luật mới).
    password: str = Field(max_length=256)
    # device_label khớp cột refresh_tokens String(100).
    device_label: str | None = Field(default=None, max_length=100)
    captcha: str = Field(max_length=4096)  # payload base64 ALTCHA


class RefreshIn(BaseModel):
    # Token thật là hex 64 ký tự (TOKEN_BYTES=32); trần 128 còn dư.
    refresh_token: str = Field(max_length=128)


class ForgotPasswordIn(BaseModel):
    email: str = Field(max_length=254)


class ResendVerificationIn(BaseModel):
    email: str = Field(max_length=254)


class ResetPasswordIn(BaseModel):
    token: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=72)  # luật service: tối đa 72 byte


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=256)  # trần rộng như LoginIn
    new_password: str = Field(min_length=8, max_length=72)  # luật service: tối đa 72 byte


class DeleteAccountIn(BaseModel):
    """Body cho DELETE /auth/me — bắt buộc nhập mật khẩu hiện tại
    để xác nhận (audit pháp lý, mục 2)."""

    password: str = Field(max_length=256)  # trần rộng như LoginIn


class CreateUserIn(BaseModel):
    """Admin tạo tài khoản (Đ15). Không cần CAPTCHA (chỉ admin gọi)."""

    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=72)  # luật service: tối đa 72 byte
    name: str | None = Field(default=None, max_length=100)
    username: str | None = Field(default=None, max_length=30)
    # role khớp cột String(10); enum user/admin vẫn do service kiểm
    # để giữ mã lỗi cũ.
    role: str = Field(default="user", max_length=10)


class SetRoleIn(BaseModel):
    role: str = Field(max_length=10)


class SetActivatedIn(BaseModel):
    is_activated: bool


class UserOut(_Out):
    id: UUID
    email: str
    username: str
    name: str | None = None
    role: str
    email_verified_at: datetime | None = None
    avatar_url: str | None = None
    ranking_public: bool | None = None
    is_activated: bool = True
    created_at: datetime | None = None
    # Denormalized từ user_study_state scope "study" ở /auth/me;
    # danh sách admin không điền (null).
    current_course_id: UUID | None = None
    current_lesson_id: UUID | None = None
    sidebar_is_collapsed: bool = False
    last_sync_at: datetime | None = None
    tour_seen: bool = False

    @field_validator("tour_seen", mode="before")
    @classmethod
    def _tour_seen_none_is_false(cls, value: object) -> object:
        # Object chưa flush/refresh (hoặc dữ liệu cũ) có thể giữ
        # tour_seen=None dù cột DB NOT NULL default false; coi như
        # chưa xem tour thay vì vỡ /auth/me.
        return False if value is None else value

    @computed_field
    @property
    def needs_username_setup(self) -> bool:
        """Tài khoản cũ username suy từ email: nhắc đặt username
        riêng, không hiện email làm username (Giám đốc báo 11/12)."""
        import re

        local = self.email.split("@", 1)[0].lower()
        derived = re.sub(r"[^a-z0-9_.]", "_", local).strip("._")
        if len(derived) < 3:
            derived = (derived + "_user").strip("._") if derived else "user"
        derived = derived[:30].strip("._") or "user"
        return self.username == derived or self.username.startswith(
            derived + "_"
        ) and self.username[len(derived) + 1 :].isdigit()


class TokenOut(BaseModel):
    """Cặp token + hồ sơ user (Giám đốc Backend chốt 11/12): login/
    refresh trả luôn ``user`` như GET /auth/me để frontend khỏi
    gọi thêm /auth/me sau đăng nhập (bớt 1 vòng DB xa)."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    access_expires_at: datetime
    refresh_expires_at: datetime
    user_id: UUID
    roles: list[str]
    user: UserOut
    current_course_id: UUID | None = None
    current_lesson_id: UUID | None = None


class MessageOut(BaseModel):
    message: str


# -- Feedback -----------------------------------------------------------


class FeedbackCreateIn(BaseModel):
    # type khớp cột String(20); enum vẫn do service kiểm.
    type: str = Field(max_length=20)
    content: str = Field(min_length=1, max_length=5000)
    page: str | None = Field(default=None, max_length=255)
    context_type: str | None = Field(default=None, max_length=50)
    context_id: str | None = Field(default=None, max_length=255)


class FeedbackUpdateIn(BaseModel):
    # status khớp cột String(20); admin_reply Text trần như content.
    # reply/is_resolved: alias UI Manager (#877).
    status: str | None = Field(default=None, max_length=20)
    admin_reply: str | None = Field(default=None, max_length=5000)
    reply: str | None = Field(default=None, max_length=5000)
    is_resolved: bool | None = None


class FeedbackOut(_Out):
    id: UUID
    user_id: UUID | None = None
    type: str
    content: str
    status: str
    page: str | None = None
    context_type: str | None = None
    context_id: str | None = None
    admin_reply: str | None = None
    reply_visibility: str | None = None
    reply_withdrawn: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
