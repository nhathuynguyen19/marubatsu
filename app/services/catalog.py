"""CatalogService — đọc nội dung Kho (chỉ đọc) — Marubatsu.

Nội dung Kho chỉ đọc với user, chỉ pipeline import/build mới ghi
(§1, §7.9). Service này KHÔNG có thao tác ghi nào, KHÔNG cần session.

Thứ tự liệt kê: sau khi bỏ cột `position` (08/12 ~13:53), thứ tự
gốc trong bài không còn trong DB — Tra cứu liệt kê theo thứ tự
không xác định (Phần 4 chốt cách hiển thị), xem §5.8.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID

from app.models import (
    Course,
    GrammarPoint,
    Lesson,
    Word,
    WordCharacter,
    WordOccurrence,
    WrittenCharacter,
)
from app.repositories.protocols import (
    CourseRepository,
    GrammarPointRepository,
    LessonRepository,
    WordCharacterRepository,
    WordOccurrenceRepository,
    WordRepository,
    WrittenCharacterRepository,
)
from .catalog_versions import (
    CatalogDelta,
    CatalogVersions,
    compute_catalog_delta,
    compute_catalog_versions,
)
from .errors import ValidationError

_PAGE = 500


@dataclass
class PublicCatalog:
    """Toàn bộ Kho công khai để trình duyệt tải trước vào cache —
    không cần đăng nhập, không có dữ liệu cá nhân (§1.1: tra cứu /
    lọc / ngữ pháp tìm trong cache, không gọi DB mỗi lần)."""

    courses: list[Course] = field(default_factory=list)
    lessons: list[Lesson] = field(default_factory=list)
    words: list[Word] = field(default_factory=list)
    occurrences: list[WordOccurrence] = field(default_factory=list)
    grammar_points: list[GrammarPoint] = field(default_factory=list)
    # Version 5 nhóm Kho (cache-delta): client lấy `catalog_version`
    # làm `last_sync` cho lần delta sau — KHÔNG dùng `now`.
    versions: CatalogVersions | None = None


class CatalogService(Protocol):
    """Đọc catalog: khóa / bài / từ / ngữ pháp / ký tự viết."""

    async def list_courses(
        self, *, offset: int = 0, limit: int = 100
    ) -> list[Course]:
        """Mọi khóa học đang hiển thị."""
        ...

    async def get_course(self, course_id: UUID) -> Course | None:
        """Một khóa theo id."""
        ...

    async def get_course_by_code(self, code: str) -> Course | None:
        """Một khóa theo mã (vd 'A2-3')."""
        ...

    async def list_lessons(
        self, course_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Lesson]:
        """Mọi bài của một khóa."""
        ...

    async def get_lesson(self, lesson_id: UUID) -> Lesson | None:
        """Một bài theo id."""
        ...

    async def list_words_in_lesson(
        self, lesson_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Word]:
        """Mọi từ trong một bài: từ chính của bài + từ liên kết qua
        `word_occurrences` (mỗi từ 1 lần, không trùng). Thứ tự không
        xác định (xem ghi chú đầu file)."""
        ...

    async def get_word(self, word_id: UUID) -> Word | None:
        """Một từ Kho theo id."""
        ...

    async def find_word_by_pair(
        self, written_form: str, reading: str
    ) -> Word | None:
        """Tìm từ Kho theo cặp (mặt chữ, cách đọc) — định danh Q7."""
        ...

    async def list_occurrences_of_word(
        self, word_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordOccurrence]:
        """Mọi lần xuất hiện của một từ — "Xuất hiện ở" (Tra cứu)."""
        ...

    async def list_grammar_in_lesson(
        self, lesson_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[GrammarPoint]:
        """Mọi điểm ngữ pháp của một bài."""
        ...

    async def get_grammar_point(
        self, grammar_point_id: str
    ) -> GrammarPoint | None:
        """Một điểm ngữ pháp theo id dạng g-uuid."""
        ...

    async def list_characters(
        self, character_type: str, *, offset: int = 0, limit: int = 100
    ) -> list[WrittenCharacter]:
        """Ký tự viết theo loại ('kanji' | 'hiragana' | 'katakana')."""
        ...

    async def get_character(
        self, character: str
    ) -> WrittenCharacter | None:
        """Một ký tự viết theo mặt chữ (kèm stroke_data)."""
        ...

    async def list_characters_of_lesson(
        self, lesson_id: UUID
    ) -> list[WrittenCharacter]:
        """Ký tự viết (kèm stroke_data) của MỘT bài — mỗi ký tự 1 lần
        (tải hết 1 lần khi chọn bài, anh dặn 10/12 15:53)."""
        ...


    async def list_characters_of_word(
        self, word_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordCharacter]:
        """Ký tự của một từ, theo đúng thứ tự vị trí trong từ."""
        ...

    async def get_full_catalog(self) -> PublicCatalog:
        """Toàn bộ Kho công khai (không dữ liệu cá nhân) — trình duyệt
        tải 1 lần khi mở trang rồi tra cứu/lọc/ngữ pháp trong cache
        (§1.1)."""
        ...

    async def get_versions(self) -> CatalogVersions:
        """Version 5 nhóm Kho (COUNT + MAX tổng hợp) — GET
        /sync/version dùng để kiểm tra nhẹ trước khi lấy delta."""
        ...

    async def get_catalog_delta(
        self, *, since: datetime
    ) -> CatalogDelta:
        """Phần thay đổi của Kho kể từ `since` (mốc phải có múi giờ)
        — GET /catalog/delta công khai, không dữ liệu user; cùng
        logic tính với GET /sync/delta (xem catalog_versions)."""
        ...

class DefaultCatalogService:
    """Bản cài đặt duy nhất — chỉ đọc qua repository protocols."""

    def __init__(
        self,
        *,
        courses: CourseRepository,
        lessons: LessonRepository,
        words: WordRepository,
        occurrences: WordOccurrenceRepository,
        grammar_points: GrammarPointRepository,
        characters: WrittenCharacterRepository,
        word_characters: WordCharacterRepository,
    ) -> None:
        self._courses = courses
        self._lessons = lessons
        self._words = words
        self._occurrences = occurrences
        self._grammar_points = grammar_points
        self._characters = characters
        self._word_characters = word_characters

    async def list_courses(
        self, *, offset: int = 0, limit: int = 100
    ) -> list[Course]:
        # Q2 cache server (V10): catalog công khai chỉ lấy dòng
        # is_public=true — dòng nháp không xuất hiện.
        return await self._courses.list(
            offset=offset, limit=limit, only_public=True
        )

    async def get_course(self, course_id: UUID) -> Course | None:
        return await self._courses.get_by_id(
            course_id, only_public=True
        )

    async def get_course_by_code(self, code: str) -> Course | None:
        return await self._courses.get_by_code(code, only_public=True)

    async def list_lessons(
        self, course_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Lesson]:
        return await self._lessons.list_by_course(
            course_id, offset=offset, limit=limit, only_public=True
        )

    async def get_lesson(self, lesson_id: UUID) -> Lesson | None:
        return await self._lessons.get_by_id(
            lesson_id, only_public=True
        )

    async def list_words_in_lesson(
        self, lesson_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Word]:
        # Từ chính của bài + từ liên kết (occurrences) — gộp, khử trùng.
        seen: set[UUID] = set()
        result: list[Word] = []
        for word in await self._words.list_by_lesson(
            lesson_id, offset=0, limit=limit, only_public=True
        ):
            if word.id not in seen:
                seen.add(word.id)
                result.append(word)
        occurrences = await self._occurrences.list_by_lesson(
            lesson_id, offset=0, limit=limit, only_public=True
        )
        # 1 query batch cho mọi từ liên kết (trước đây 1 get_by_id cho
        # mỗi occurrence — N+1: mỗi request giữ 1 kết nối pool qua
        # hàng chục–hàng trăm round-trip, 66 bài tải song song làm
        # cạn pool 15 kết nối của Supabase session pooler -> 500 lẻ tẻ).
        # Giữ đúng thứ tự cũ: từ liên kết theo thứ tự occurrences.
        missing: set[UUID] = set()
        missing_ids: list[UUID] = []
        for occ in occurrences:
            if occ.word_id not in seen and occ.word_id not in missing:
                missing.add(occ.word_id)
                missing_ids.append(occ.word_id)
        by_id = {
            w.id: w
            for w in await self._words.list_by_ids(
                missing_ids, only_public=True
            )
        }
        for occ in occurrences:
            word = by_id.get(occ.word_id)
            if word is None or word.id in seen:
                continue
            seen.add(word.id)
            result.append(word)
        return result[offset : offset + limit] if offset else result[:limit]

    async def get_word(self, word_id: UUID) -> Word | None:
        return await self._words.get_by_id(word_id, only_public=True)

    async def find_word_by_pair(
        self, written_form: str, reading: str
    ) -> Word | None:
        return await self._words.get_by_pair(
            written_form, reading, only_public=True
        )

    async def list_occurrences_of_word(
        self, word_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordOccurrence]:
        return await self._occurrences.list_by_word(
            word_id, offset=offset, limit=limit, only_public=True
        )

    async def list_grammar_in_lesson(
        self, lesson_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[GrammarPoint]:
        return await self._grammar_points.list_by_lesson(
            lesson_id, offset=offset, limit=limit, only_public=True
        )

    async def get_grammar_point(
        self, grammar_point_id: str
    ) -> GrammarPoint | None:
        return await self._grammar_points.get_by_id(
            grammar_point_id, only_public=True
        )

    async def list_characters(
        self, character_type: str, *, offset: int = 0, limit: int = 100
    ) -> list[WrittenCharacter]:
        return await self._characters.list_by_type(
            character_type, offset=offset, limit=limit, only_public=True
        )

    async def get_character(
        self, character: str
    ) -> WrittenCharacter | None:
        return await self._characters.get_by_character(
            character, only_public=True
        )

    async def list_characters_of_lesson(
        self, lesson_id: UUID
    ) -> list[WrittenCharacter]:
        return await self._characters.list_by_lesson(
            lesson_id, only_public=True
        )

    async def list_characters_of_word(
        self, word_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordCharacter]:
        return await self._word_characters.list_by_word(
            word_id, offset=offset, limit=limit
        )

    async def get_full_catalog(self) -> PublicCatalog:
        return PublicCatalog(
            courses=await self._page(
                lambda o, l: self._courses.list(
                    offset=o, limit=l, only_public=True
                )
            ),
            lessons=await self._page(
                lambda o, l: self._lessons.list(
                    offset=o, limit=l, only_public=True
                )
            ),
            words=await self._page(
                lambda o, l: self._words.list(
                    offset=o, limit=l, only_public=True
                )
            ),
            occurrences=await self._page(
                lambda o, l: self._occurrences.list(
                    offset=o, limit=l, only_public=True
                )
            ),
            grammar_points=await self._page(
                lambda o, l: self._grammar_points.list(
                    offset=o, limit=l, only_public=True
                )
            ),
            versions=await self.get_versions(),
        )

    async def get_versions(self) -> CatalogVersions:
        return await compute_catalog_versions(
            courses=self._courses,
            lessons=self._lessons,
            words=self._words,
            occurrences=self._occurrences,
            grammar_points=self._grammar_points,
            only_public=True,
        )

    async def get_catalog_delta(
        self, *, since: datetime
    ) -> CatalogDelta:
        if since.tzinfo is None:
            raise ValidationError("mốc đồng bộ `since` phải có múi giờ")
        now = datetime.now(timezone.utc)
        # Cùng logic tính với GET /sync/delta — chỉ Kho, không dữ
        # liệu user (xem catalog_versions).
        return await compute_catalog_delta(
            courses=self._courses,
            lessons=self._lessons,
            words=self._words,
            only_public=True,
            occurrences=self._occurrences,
            grammar_points=self._grammar_points,
            since=since,
            now=now,
        )

    @staticmethod
    async def _page(fetch) -> list:
        # Quét toàn bộ theo trang 500 — giống SyncService._page.
        result: list = []
        offset = 0
        while True:
            batch = await fetch(offset, _PAGE)
            if not batch:
                break
            result.extend(batch)
            offset += len(batch)
        return result
