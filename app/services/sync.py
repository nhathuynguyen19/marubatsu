"""SyncService — đọc đồng bộ (delta + toàn bộ) — Marubatsu (Phần 3 §1.1).

Ràng buộc §1.1: trình duyệt giữ bản sao local đầy đủ, mở trang đọc
local trước; đồng bộ nền chỉ lấy/gửi PHẦN THAY ĐỔI kể từ lần đồng bộ
trước (dựa vào `edited_at` / `updated_at` / `last_marked_at`).
Service này chỉ ĐỌC để trả delta — không tính FSRS, không xây deck.

Ghi chú về mốc thời gian:
- `courses` / `lessons` KHÔNG có cột thời gian nên delta luôn trả
  toàn bộ danh sách (66 bài — rẻ, luôn mới).
- `words` / `custom_words`: đổi khi `created_at` / `edited_at` >= mốc.
  Service xóa mềm / khôi phục luôn đóng dấu `edited_at = lúc xóa`
  (xem WordService) để delta bắt được; nếu không, từ bị xóa mềm mà
  `edited_at` cũ sẽ lọt khỏi delta.
- `learning_progress`: đổi khi `last_marked_at` >= mốc. Reset tiến độ
  = xóa vật lý dòng nên delta KHÔNG phát hiện được dòng đã mất —
  trình duyệt phải lấy lại toàn bộ tiến độ khi đăng nhập (hoặc Phần 5
  thêm mốc đồng bộ cho reset — để mở, xem báo cáo Service).
- `user_study_state`: đổi khi `updated_at` >= mốc.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.models import (
    Course,
    CustomWord,
    GrammarPoint,
    LearningProgress,
    Lesson,
    UserStudyState,
    Word,
    WordOccurrence,
)
from app.repositories.protocols import (
    CourseRepository,
    CustomWordRepository,
    GrammarPointRepository,
    LearningProgressRepository,
    LessonRepository,
    UserStudyStateRepository,
    WordOccurrenceRepository,
    WordRepository,
)
from .errors import ValidationError

_PAGE = 500


@dataclass
class Delta:
    """Phần thay đổi kể từ `since` — trình duyệt áp lên bản local."""

    since: datetime
    now: datetime
    courses: list[Course] = field(default_factory=list)
    lessons: list[Lesson] = field(default_factory=list)
    words: list[Word] = field(default_factory=list)
    deleted_word_ids: list[UUID] = field(default_factory=list)
    custom_words: list[CustomWord] = field(default_factory=list)
    deleted_custom_word_ids: list[UUID] = field(default_factory=list)
    progress: list[LearningProgress] = field(default_factory=list)
    study_states: list[UserStudyState] = field(default_factory=list)


@dataclass
class FullCatalog:
    """Toàn bộ dữ liệu để trình duyệt xây bản sao local lần đầu."""

    courses: list[Course] = field(default_factory=list)
    lessons: list[Lesson] = field(default_factory=list)
    words: list[Word] = field(default_factory=list)
    occurrences: list[WordOccurrence] = field(default_factory=list)
    grammar_points: list[GrammarPoint] = field(default_factory=list)
    custom_words: list[CustomWord] = field(default_factory=list)
    progress: list[LearningProgress] = field(default_factory=list)
    study_states: list[UserStudyState] = field(default_factory=list)


class SyncService(Protocol):
    """Đọc đồng bộ: delta theo mốc + toàn bộ lần đầu."""

    async def get_delta(self, *, user_id: UUID, since: datetime) -> Delta:
        """Phần thay đổi của user kể từ `since` (mốc phải có múi giờ)."""
        ...

    async def get_full_catalog(self, *, user_id: UUID) -> FullCatalog:
        """Toàn bộ Kho đang hiển thị + dữ liệu cá nhân của user."""
        ...


class DefaultSyncService:
    """Bản cài đặt duy nhất — chỉ đọc qua repository protocols."""

    def __init__(
        self,
        *,
        courses: CourseRepository,
        lessons: LessonRepository,
        words: WordRepository,
        occurrences: WordOccurrenceRepository,
        grammar_points: GrammarPointRepository,
        custom_words: CustomWordRepository,
        progress: LearningProgressRepository,
        study_states: UserStudyStateRepository,
    ) -> None:
        self._courses = courses
        self._lessons = lessons
        self._words = words
        self._occurrences = occurrences
        self._grammar_points = grammar_points
        self._custom_words = custom_words
        self._progress = progress
        self._study_states = study_states

    async def get_delta(self, *, user_id: UUID, since: datetime) -> Delta:
        if since.tzinfo is None:
            raise ValidationError("mốc đồng bộ `since` phải có múi giờ")
        from datetime import timezone

        now = datetime.now(timezone.utc)
        courses = await self._all_courses()
        lessons = await self._all_lessons()

        words: list[Word] = []
        deleted_word_ids: list[UUID] = []
        for word in await self._all_words(include_deleted=True):
            if word.is_deleted:
                if self._changed(word, since):
                    deleted_word_ids.append(word.id)
            elif self._changed(word, since):
                words.append(word)

        custom_words: list[CustomWord] = []
        deleted_custom_word_ids: list[UUID] = []
        for row in await self._all_custom_words(user_id):
            if row.is_deleted:
                if self._changed(row, since):
                    deleted_custom_word_ids.append(row.id)
            elif self._changed(row, since):
                custom_words.append(row)

        progress = [
            row
            for row in await self._all_progress(user_id)
            if row.last_marked_at >= since
        ]
        study_states = [
            row
            for row in await self._all_study_states(user_id)
            if row.updated_at is not None and row.updated_at >= since
        ]
        return Delta(
            since=since,
            now=now,
            courses=courses,
            lessons=lessons,
            words=words,
            deleted_word_ids=deleted_word_ids,
            custom_words=custom_words,
            deleted_custom_word_ids=deleted_custom_word_ids,
            progress=progress,
            study_states=study_states,
        )

    async def get_full_catalog(self, *, user_id: UUID) -> FullCatalog:
        return FullCatalog(
            courses=await self._all_courses(),
            lessons=await self._all_lessons(),
            words=await self._all_words(),
            occurrences=await self._all_occurrences(),
            grammar_points=await self._all_grammar_points(),
            custom_words=await self._all_custom_words(user_id),
            progress=await self._all_progress(user_id),
            study_states=await self._all_study_states(user_id),
        )

    # -- Quét toàn bộ theo trang ---------------------------------------

    @staticmethod
    def _changed(row: Word | CustomWord, since: datetime) -> bool:
        if row.created_at is not None and row.created_at >= since:
            return True
        edited_at = getattr(row, "edited_at", None)
        return edited_at is not None and edited_at >= since

    async def _all_courses(self) -> list[Course]:
        return await self._page(lambda o, l: self._courses.list(offset=o, limit=l))

    async def _all_lessons(self) -> list[Lesson]:
        return await self._page(lambda o, l: self._lessons.list(offset=o, limit=l))

    async def _all_words(
        self, *, include_deleted: bool = False
    ) -> list[Word]:
        return await self._page(
            lambda o, l: self._words.list(
                offset=o, limit=l, include_deleted=include_deleted
            )
        )

    async def _all_occurrences(self) -> list[WordOccurrence]:
        return await self._page(
            lambda o, l: self._occurrences.list(offset=o, limit=l)
        )

    async def _all_grammar_points(self) -> list[GrammarPoint]:
        return await self._page(
            lambda o, l: self._grammar_points.list(offset=o, limit=l)
        )

    async def _all_custom_words(self, user_id: UUID) -> list[CustomWord]:
        return await self._page(
            lambda o, l: self._custom_words.list_by_user(
                user_id, offset=o, limit=l, include_deleted=True
            )
        )

    async def _all_progress(self, user_id: UUID) -> list[LearningProgress]:
        return await self._page(
            lambda o, l: self._progress.list_by_user(
                user_id, offset=o, limit=l
            )
        )

    async def _all_study_states(self, user_id: UUID) -> list[UserStudyState]:
        return await self._page(
            lambda o, l: self._study_states.list_by_user(
                user_id, offset=o, limit=l
            )
        )

    @staticmethod
    async def _page(fetch) -> list:
        result: list = []
        offset = 0
        while True:
            batch = await fetch(offset, _PAGE)
            if not batch:
                break
            result.extend(batch)
            offset += len(batch)
        return result
