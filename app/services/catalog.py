"""CatalogService — đọc nội dung Kho — Marubatsu.

Nội dung Kho chỉ đọc với user, chỉ pipeline import/build mới ghi
(§1, §7.9). Ngoại lệ duy nhất: admin ghi kiến thức nền qua service
này (Đ15, router /kho/foundations) — các thao tác ghi dùng `@atomic`
nên service giữ session (ServiceBase).

Thứ tự liệt kê: sau khi bỏ cột `position` (08/12 ~13:53), thứ tự
gốc trong bài không còn trong DB — Tra cứu liệt kê theo thứ tự
không xác định (Phần 4 chốt cách hiển thị), xem §5.8.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Course,
    GrammarFoundation,
    GrammarPoint,
    Kanji,
    Lesson,
    Word,
    WordCharacter,
    WordOccurrence,
    WrittenCharacter,
)
from app.search_text import normalize_search_text, search_text_matches
from app.repositories.protocols import (
    CourseRepository,
    GrammarFoundationRepository,
    GrammarPointRepository,
    KanjiRepository,
    LessonRepository,
    WordCharacterRepository,
    WordOccurrenceRepository,
    WordRepository,
    WrittenCharacterRepository,
)
from .catalog_cache import CatalogCache, PreloadResult
from .catalog_versions import (
    CatalogDelta,
    CatalogVersions,
    compute_catalog_delta,
    compute_catalog_delta_from_cache,
    compute_catalog_versions,
)
from .common import (
    ServiceBase,
    atomic,
    has_format_chars,
    strip_format_chars,
)
from .errors import (
    ForbiddenError,
    NotFoundError,
    ServiceError,
    ValidationError,
)

_log = logging.getLogger("marubatsu.catalog")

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
    # Version 8 nhóm Kho (cache-delta): client lấy `catalog_version`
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

    async def list_all_lessons(
        self, *, offset: int = 0, limit: int = 1000
    ) -> list[Lesson]:
        """Mọi bài công khai mọi khóa — frontend nạp lại cả nhóm
        lessons khi version đổi (mergeDelta), phục vụ từ RAM."""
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

    async def list_grammar_by_course(
        self,
        course_id: UUID | None = None,
        *,
        lesson_id: UUID | None = None,
        query: str | None = None,
        tag: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[GrammarPoint]:
        """Lọc/tìm ngữ pháp khóa/bài/nhãn, mặc định tất cả."""
        ...

    async def create_grammar_point(
        self, **fields
    ) -> GrammarPoint:
        """Admin tạo điểm ngữ pháp, course_id đồng bộ từ bài."""
        ...

    async def update_grammar_point(
        self, grammar_point_id: str, **fields
    ) -> GrammarPoint:
        """Admin sửa điểm ngữ pháp, đổi bài thì course_id theo bài.
        `is_deleted=False` khôi phục điểm đã xóa mềm."""
        ...

    async def delete_grammar_point(
        self, grammar_point_id: str
    ) -> GrammarPoint:
        """Admin xóa mềm điểm ngữ pháp: is_deleted=True, khôi phục
        được qua PATCH với is_deleted=False."""
        ...

    async def create_foundation(
        self, *, is_admin: bool = False, **fields
    ) -> GrammarFoundation:
        """Admin tạo kiến thức nền mới trong Kho (Đ15)."""
        ...

    async def update_foundation(
        self,
        *,
        foundation_id: UUID,
        is_admin: bool = False,
        **fields,
    ) -> GrammarFoundation:
        """Admin sửa kiến thức nền trong Kho (Đ15) — chỉ sửa trường
        được truyền lên. `is_deleted` đặt False để khôi phục mục đã
        xóa mềm. `example=None` (không truyền) thì giữ nguyên."""
        ...

    async def delete_foundation(
        self, *, foundation_id: UUID, is_admin: bool = False
    ) -> GrammarFoundation:
        """Admin xóa mềm kiến thức nền trong Kho (Đ15): is_deleted =
        True, khôi phục được qua PATCH với is_deleted=False."""
        ...

    async def list_foundations(
        self,
        *,
        is_deleted: bool | None = None,
        offset: int = 0,
        limit: int | None = None,
        group_name: str | None = None,
        level: str | None = None,
        tag: str | None = None,
        q: str | None = None,
        public_only: bool = False,
    ) -> tuple[list[GrammarFoundation], int]:
        """Danh sách admin của kiến thức nền (lọc trạng thái xóa mềm,
        phân trang; không limit thì trả tất cả). Trả (items, total)."""
        ...

    async def list_characters(
        self,
        character_type: str | None,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[WrittenCharacter]:
        """Ký tự viết theo loại ('kanji' | 'hiragana' | 'katakana').

        `character_type=None` thì trả tất cả các loại — client tải
        hết 1 lần lúc mở trang lần đầu (bước 5 kế hoạch cache, §3.4),
        truyền `limit` lớn để lấy hết trong 1 lần gọi.
        """
        ...

    async def list_kanji(self) -> list[Kanji]:
        """Toàn bộ chữ kanji công khai — GET /catalog/kanji để
        frontend tải 1 lần rồi cache + lọc/tìm phía client (§3.4)."""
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
        """Version 8 nhóm Kho (COUNT + MAX tổng hợp) — GET
        /sync/version dùng để kiểm tra nhẹ trước khi lấy delta."""
        ...

    async def get_catalog_delta(
        self, *, since: datetime
    ) -> CatalogDelta:
        """Phần thay đổi của Kho kể từ `since` (mốc phải có múi giờ)
        — GET /catalog/delta công khai, không dữ liệu user; cùng
        logic tính với GET /sync/delta (xem catalog_versions)."""
        ...

class DefaultCatalogService(ServiceBase):
    """Bản cài đặt duy nhất — đọc qua repository protocols + ghi kiến
    thức nền cho admin (Đ15)."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        courses: CourseRepository,
        lessons: LessonRepository,
        words: WordRepository,
        occurrences: WordOccurrenceRepository,
        grammar_points: GrammarPointRepository,
        kanji: KanjiRepository,
        foundations: GrammarFoundationRepository,
        characters: WrittenCharacterRepository,
        word_characters: WordCharacterRepository,
        cache: CatalogCache | None = None,
    ) -> None:
        super().__init__(session)
        self._courses = courses
        self._lessons = lessons
        self._words = words
        self._occurrences = occurrences
        self._grammar_points = grammar_points
        self._kanji = kanji
        self._foundations = foundations
        self._characters = characters
        self._word_characters = word_characters
        # Bước 2: RAM cache dữ liệu chung (None = chưa có cache, đọc
        # DB như cũ — test cũ + service xây tay không truyền cache).
        self._cache = cache

    async def _use_cache(self) -> bool:
        """Cache dùng được cho lần đọc này không — chờ preload nếu
        đang tải (tối đa 30s, xem `wait_ready`); False thì caller đọc
        DB như cũ (fallback khi preload lỗi/timeout)."""
        cache = self._cache
        if cache is None:
            return False
        if cache.available:
            return True
        return await cache.wait_ready()

    async def _cache_versions(self) -> CatalogVersions | None:
        """Version Kho từ RAM + tái kiểm tra lười (§5.3C) — None khi
        cache chưa sẵn (caller đọc DB)."""
        cache = self._cache
        if cache is None:
            return None
        return await cache.get_versions(
            courses=self._courses,
            lessons=self._lessons,
            words=self._words,
            occurrences=self._occurrences,
            grammar_points=self._grammar_points,
            kanji=self._kanji,
            foundations=self._foundations,
            written_characters=self._characters,
            word_characters=self._word_characters,
        )

    # -- RAM cache, bước 3 (write-through + reload) -------------------

    async def revalidate_cache(
        self, *, force: bool = True
    ) -> CatalogVersions | None:
        """Tái kiểm tra RAM cache với DB (§5.3C, bước 3) — dùng repos
        của service (không cần session mới); task nền + hook sau ghi
        gọi qua đây. None khi chưa có cache / cache chưa ready."""
        cache = self._cache
        if cache is None:
            return None
        return await cache.revalidate(
            courses=self._courses,
            lessons=self._lessons,
            words=self._words,
            occurrences=self._occurrences,
            grammar_points=self._grammar_points,
            kanji=self._kanji,
            foundations=self._foundations,
            written_characters=self._characters,
            word_characters=self._word_characters,
            force=force,
        )

    async def reload_cache(self) -> PreloadResult:
        """Tải lại toàn bộ RAM cache từ DB (§5.4, bước 3) — POST
        /admin/cache/reload dùng sau seed/migration/sửa SQL tay; dùng
        chung preload (hoán đổi nguyên tử, chỉ khi toàn bộ thành
        công). ServiceError khi chưa có cache (production luôn có
        cache — main.py khởi tạo ở lifespan)."""
        cache = self._cache
        if cache is None:
            raise ServiceError("catalog cache chua khoi tao")
        return await cache.preload(
            courses=self._courses,
            lessons=self._lessons,
            words=self._words,
            occurrences=self._occurrences,
            word_characters=self._word_characters,
            characters=self._characters,
            grammar_points=self._grammar_points,
            foundations=self._foundations,
            kanji=self._kanji,
        )

    async def sync_cache_after_write(
        self,
        *,
        words: Iterable[Word] = (),
        hard_deleted_word_ids: Iterable[UUID] = (),
        occurrences: Iterable[WordOccurrence] = (),
        deleted_occurrence_ids: Iterable[UUID] = (),
        foundations: Iterable[GrammarFoundation] = (),
        revalidate: bool = True,
    ) -> None:
        """Đồng bộ RAM cache sau khi endpoint quản lý ghi thành công
        (§5.4 + §5.3C, bước 3). CHỈ router gọi, SAU KHI service đã
        commit (service dùng @atomic nên lúc trả về là đã commit) —
        không gọi trong service (service không biết cache đã commit
        chưa lúc đang chạy).

        - Write-through từng dòng đã biết (lấy từ response body).
        - Lỗi write-through từng dòng → log ERROR + mark_dirty nhóm
          đó (không fail request — lần tái kiểm tra tiếp theo reload
          nhóm đó từ DB).
        - ``revalidate=True`` (mặc định): tái kiểm tra ngay từ DB
          (force) để bắt hiệu ứng phụ response không trả về (vd Đ18
          tạo occurrence trong update_kho_word, xóa hẳn làm MAX đổi)
          + sửa version; DB lỗi thì giữ RAM cũ + log WARNING.
        - Không bao giờ raise ra ngoài — cache tự lành trong 60s
          (task nền / lazy). Không có cache → không làm gì."""
        cache = self._cache
        if cache is None:
            return
        for word in words:
            try:
                await cache.apply_word(word)
            except Exception as exc:  # noqa: BLE001 — cache lỗi không fail ghi
                _log.exception(
                    "write-through tu Kho that bai (%s) — danh dirty "
                    "nhom words",
                    exc,
                )
                cache.mark_dirty("words")
        for word_id in hard_deleted_word_ids:
            try:
                await cache.apply_word_hard_deleted(word_id)
            except Exception as exc:  # noqa: BLE001 — xem trên
                _log.exception(
                    "write-through xoa han tu Kho that bai (%s) — danh "
                    "dirty nhom words",
                    exc,
                )
                cache.mark_dirty("words")
        for occ in occurrences:
            try:
                await cache.apply_occurrence(occ)
            except Exception as exc:  # noqa: BLE001 — xem trên
                _log.exception(
                    "write-through occurrence Kho that bai (%s) — danh "
                    "dirty nhom occurrences",
                    exc,
                )
                cache.mark_dirty("occurrences")
        for occ_id in deleted_occurrence_ids:
            try:
                await cache.apply_occurrence_deleted(occ_id)
            except Exception as exc:  # noqa: BLE001 — xem trên
                _log.exception(
                    "write-through go occurrence Kho that bai (%s) — "
                    "danh dirty nhom occurrences",
                    exc,
                )
                cache.mark_dirty("occurrences")
        for row in foundations:
            try:
                await cache.apply_foundation(row)
            except Exception as exc:  # noqa: BLE001 — xem trên
                _log.exception(
                    "write-through kien thuc nen that bai (%s) — danh "
                    "dirty nhom foundations",
                    exc,
                )
                cache.mark_dirty("foundations")
        if revalidate:
            try:
                await self.revalidate_cache(force=True)
            except Exception as exc:  # noqa: BLE001 — cache lỗi không fail ghi
                _log.warning(
                    "tai kiem tra ngay sau ghi that bai (%s) — cache tu "
                    "lanh trong 60s",
                    exc,
                )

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
        # Ma khoa luu canonical chu hoa (vd 'A2-3'): chuan hoa khoa
        # tra cuu strip + upper nhu tra tu theo cap/tra ky tu, tranh
        # 'a2-3' hoac thua khoang trang hai dau tra 404 du khoa co.
        return await self._courses.get_by_code(
            code.strip().upper(), only_public=True
        )

    async def list_lessons(
        self, course_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Lesson]:
        return await self._lessons.list_by_course(
            course_id, offset=offset, limit=limit, only_public=True
        )

    async def list_all_lessons(
        self, *, offset: int = 0, limit: int = 1000
    ) -> list[Lesson]:
        # RAM sẵn thì phục vụ từ RAM (frontend mergeDelta gọi khi
        # version nhóm lessons đổi để nạp lại cả nhóm, gồm loại bài
        # đã xóa cứng khỏi cache client); chưa sẵn/lỗi đọc DB.
        # Parity DB: chỉ dòng công khai chưa xóa mềm/tắt, thứ tự
        # khóa chính, phân trang offset/limit như list().
        if await self._use_cache():
            cache = self._cache
            assert cache is not None
            rows = sorted(
                (
                    lesson
                    for lesson in cache.lessons.values()
                    if lesson.is_activated is not False
                ),
                key=lambda lesson: lesson.id,
            )
            return rows[offset : offset + limit]
        return await self._lessons.list(
            offset=offset, limit=limit, only_public=True
        )

    async def get_lesson(self, lesson_id: UUID) -> Lesson | None:
        return await self._lessons.get_by_id(
            lesson_id, only_public=True
        )

    def _list_words_in_lesson_from_cache(
        self, cache: CatalogCache, lesson_id: UUID, offset: int, limit: int
    ) -> list[Word]:
        # RAM đồng bộ (không await) để đọc dict nguyên tử trong asyncio.
        # Parity DB: sort theo id (ORDER BY khóa chính), lấy limit đầu,
        # merge/dedupe và slice cuối giống hệt đường DB. Cache chỉ chứa
        # dòng công khai chưa xóa mềm; lọc thêm is_activated cho khớp
        # visibility của DB.
        primary = sorted(
            (
                w
                for w in cache.words.values()
                if w.lesson_id == lesson_id and w.is_activated is not False
            ),
            key=lambda w: w.id,
        )[:limit]
        seen: set[UUID] = set()
        result: list[Word] = []
        for word in primary:
            if word.id not in seen:
                seen.add(word.id)
                result.append(word)
        occurrences = sorted(
            (o for o in cache.occurrences.values() if o.lesson_id == lesson_id),
            key=lambda o: o.id,
        )[:limit]
        for occ in occurrences:
            # Từ liên kết tra trong RAM; bỏ qua nếu thiếu (nháp/đã xóa
            # mềm không vào cache) hoặc chưa activated như DB.
            word = cache.words.get(occ.word_id)
            if (
                word is None
                or word.is_activated is False
                or word.id in seen
            ):
                continue
            seen.add(word.id)
            result.append(word)
        return result[offset : offset + limit] if offset else result[:limit]

    async def list_words_in_lesson(
        self, lesson_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Word]:
        # Cache RAM sẵn thì phục vụ từ RAM (cold loader trang Học gọi
        # 66 lần endpoint này — đọc DB mỗi lần 2,8–4,0s trên production
        # làm tổng số từ chờ hơn 127s). Chưa sẵn/lỗi thì đọc DB như cũ.
        if await self._use_cache():
            cache = self._cache
            if cache is not None and cache.available:
                return self._list_words_in_lesson_from_cache(
                    cache, lesson_id, offset, limit
                )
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
        # Chuan hoa khoa tra cuu nhu duong ghi cap (words.py/sync.py):
        # truy van thua khoang trang hai dau hoac dang NFD (ka +
        # dakuten ket hop) van khop tu Kho dang NFC. Ky tu dinh
        # dang vo hinh/bidi (Cf) dan tu web/PDF bi loai khoi khoa
        # truy van de khop tu sach (duong ghi chan Cf han).
        return await self._words.get_by_pair(
            strip_format_chars(
                unicodedata.normalize("NFC", written_form.strip())
            ),
            strip_format_chars(
                unicodedata.normalize("NFC", reading.strip())
            ),
            only_public=True,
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

    async def list_grammar_by_course(
        self,
        course_id: UUID | None = None,
        *,
        lesson_id: UUID | None = None,
        query: str | None = None,
        tag: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[GrammarPoint]:
        return await self._grammar_points.list_by_course(
            course_id,
            lesson_id=lesson_id,
            query=query,
            tag=tag,
            offset=offset,
            limit=limit,
            only_public=True,
        )

    async def _grammar_course_id(
        self, lesson_id: UUID, course_id: UUID | None
    ) -> UUID:
        lesson = await self._lessons.get_by_id(lesson_id)
        if lesson is None:
            raise NotFoundError(f"không có bài {lesson_id}")
        if course_id is not None and course_id != lesson.course_id:
            raise ValidationError(
                "course_id không khớp khóa của bài — course_id "
                "được đồng bộ từ lesson_id"
            )
        return lesson.course_id

    _GRAMMAR_EXTRAS = {
        "tags", "examples_list", "relation_ids", "foundation_ids",
        "source_title", "source_url",
    }

    @classmethod
    def _pop_grammar_extras(cls, fields: dict) -> dict:
        extras = {}
        for key in cls._GRAMMAR_EXTRAS:
            if key in fields:
                value = fields.pop(key)
                if value is not None:
                    extras[key] = (
                        [e.model_dump() if hasattr(e, "model_dump")
                         else e for e in value]
                        if key == "examples_list" else value
                    )
        # Ký tự định dạng vô hình/bidi (Cf) trong văn bản ngữ
        # pháp: title/pattern/usage toàn Cf truthy nên qua kiểm
        # trống thành điểm trắng, bidi đảo chiều hiển thị mẫu
        # câu, search_keywords/tag/source_title chứa Cf tách
        # khóa tìm kiếm/slug/unique nguồn khỏi bản sạch. Chặn
        # trước mọi mutation như cặp từ/nghĩa (#866/#869).
        def _reject_cf(value) -> None:
            if value is not None and has_format_chars(str(value)):
                raise ValidationError(
                    "văn bản ngữ pháp không được chứa ký tự "
                    "định dạng vô hình/bidi",
                    reason="grammar_format_chars",
                )

        for key in ("title", "pattern", "usage", "meaning_vi",
                    "formula", "notes", "search_keywords", "url"):
            _reject_cf(fields.get(key))
        _reject_cf(extras.get("source_title"))
        _reject_cf(extras.get("source_url"))
        for raw in extras.get("tags") or []:
            _reject_cf(raw)
        for raw in extras.get("examples_list") or []:
            data = raw if isinstance(raw, dict) else {
                "sentence_jp": raw
            }
            for key in ("sentence_jp", "reading", "meaning_vi"):
                _reject_cf(data.get(key))
        # Trường văn bản lõi mới strip, chưa chuẩn hóa NFC như
        # tag/nguồn (#814) và nghĩa từ (#844): cùng một nội
        # dung dạng NFD (tiếng Việt xếp dấu, dakuten kết hợp)
        # và NFC lưu hai dạng tùy client. NFC sau strip, trống
        # thành None, khoảng trắng bên trong giữ nguyên.
        for key in ("meaning_vi", "formula", "notes",
                    "search_keywords"):
            if fields.get(key) is not None:
                fields[key] = unicodedata.normalize(
                    "NFC", str(fields[key]).strip()
                ) or None
        # Trường lõi title/pattern/usage: schema chỉ kẹp trần độ
        # dài nên rỗng/toàn khoảng trắng vẫn lọt thành điểm ngữ
        # pháp trắng trong catalog. Cắt khoảng trắng hai đầu và
        # chặn trống trước mọi mutation (tạo + sửa dùng chung).
        for key in ("title", "pattern", "usage"):
            if fields.get(key) is not None:
                fields[key] = unicodedata.normalize(
                    "NFC", str(fields[key]).strip()
                )
                if not fields[key]:
                    raise ValidationError(
                        "tiêu đề, mẫu và cách dùng ngữ pháp "
                        "không được trống",
                        reason="grammar_field_empty",
                    )
        # source_title toàn khoảng trắng là truthy nên repository
        # tạo GrammarSource title rỗng; coi như không gửi nguồn.
        # grammar_sources.title unique + get-or-create nguyên văn:
        # chuẩn hóa NFC như cặp từ, không để cùng một nguồn dạng
        # NFD/NFC thành hai dòng trùng nhau.
        if extras.get("source_title") is not None:
            extras["source_title"] = (
                unicodedata.normalize(
                    "NFC", str(extras["source_title"]).strip()
                )
                or None
            )
            if extras["source_title"] is None:
                extras.pop("source_title")
        # url/source_url khoảng trắng thành link hỏng/trắng;
        # chuẩn hóa như source_title, trống thành None.
        if fields.get("url") is not None:
            fields["url"] = str(fields["url"]).strip() or None
        if extras.get("source_url") is not None:
            extras["source_url"] = (
                str(extras["source_url"]).strip() or None
            )
        # Ví dụ: sentence_jp đã strip ở repository nhưng
        # reading/meaning_vi ghi nguyên văn, toàn khoảng trắng
        # thành chuỗi trắng. Chuẩn hóa tại service cho cả hai
        # repository; khoảng trắng bên trong giữ nguyên.
        if extras.get("examples_list") is not None:
            examples = []
            for raw in extras["examples_list"]:
                data = dict(raw) if isinstance(raw, dict) else {
                    "sentence_jp": str(raw)
                }
                sentence = unicodedata.normalize(
                    "NFC",
                    str(data.get("sentence_jp", "")).strip(),
                )
                if not sentence:
                    continue
                data["sentence_jp"] = sentence
                for key in ("reading", "meaning_vi"):
                    if data.get(key) is not None:
                        data[key] = unicodedata.normalize(
                            "NFC", str(data[key]).strip()
                        ) or None
                examples.append(data)
            extras["examples_list"] = examples
        if fields.get("sort_order") is not None:
            fields["sort_order"] = int(fields["sort_order"])
        if extras.get("tags") is not None:
            # grammar_tags.slug unique: hai tag khác tên nhưng cùng
            # slug ("A B"/"A-B", tag tiếng Việt mất dấu) là cùng một
            # tag ở DB; giữ tên đầu tiên cho mỗi slug, không để
            # repository add hai link cùng khóa chính thành 500.
            seen_slugs: set[str] = set()
            tags: list[str] = []
            for raw in extras["tags"]:
                # Tag tiếng Nhật dạng NFD (か + dakuten kết hợp)
                # slug fallback name.lower() cũng NFD, khác slug
                # NFC nên thành hai dòng tag trùng nhau; chuẩn
                # hóa NFC trước dedupe slug/ghi như cặp từ.
                name = unicodedata.normalize(
                    "NFC", str(raw).strip()
                )
                if not name:
                    continue
                slug = re.sub(
                    r"[^a-z0-9]+", "-", name.lower()
                ).strip("-") or name.lower()
                if slug in seen_slugs:
                    continue
                seen_slugs.add(slug)
                tags.append(name)
            extras["tags"] = tags
        return extras

    async def _validate_grammar_links(
        self, fields: dict, extras: dict, self_id: str | None = None
    ) -> None:
        """Chặn canonical/relation/foundation trỏ dòng đã xóa hẳn.

        Admin còn cache id cũ mà service ghi thẳng xuống FK thì
        Postgres IntegrityError thành 500, không rõ liên kết nào
        hỏng. Kiểm tồn tại trước mọi mutation; dòng còn kể cả xóa
        mềm/tắt vẫn thỏa FK nên giữ hành vi cũ.
        """
        canonical = fields.get("canonical_point_id")
        if canonical is not None:
            canonical = str(canonical).strip()
            fields["canonical_point_id"] = canonical
        relation_ids = extras.get("relation_ids")
        if relation_ids is not None:
            relation_ids = list(
                dict.fromkeys(str(i).strip() for i in relation_ids)
            )
            extras["relation_ids"] = relation_ids
        grammar_ids = list(
            dict.fromkeys(
                [canonical] if canonical else []
            )
        )
        for relation_id in relation_ids or []:
            if relation_id not in grammar_ids:
                grammar_ids.append(relation_id)
        if canonical == "" or "" in (relation_ids or []):
            # Chuỗi rỗng không phải id của dòng nào; để xuống DB
            # cũng chỉ là FK ghost.
            if canonical == "":
                raise NotFoundError(
                    "không có điểm ngữ pháp chuẩn ",
                    reason="grammar_canonical_not_found",
                )
            raise NotFoundError(
                "không có điểm ngữ pháp liên quan ",
                reason="grammar_relation_not_found",
            )
        if grammar_ids:
            alive = {
                row.id
                for row in await self._grammar_points.get_many_by_ids(
                    grammar_ids,
                    include_deleted=True,
                    include_inactive=True,
                )
            }
            if canonical and canonical not in alive:
                raise NotFoundError(
                    f"không có điểm ngữ pháp chuẩn {canonical}",
                    reason="grammar_canonical_not_found",
                )
            for relation_id in relation_ids or []:
                if relation_id not in alive:
                    raise NotFoundError(
                        "không có điểm ngữ pháp liên quan "
                        f"{relation_id}",
                        reason="grammar_relation_not_found",
                    )
        if canonical:
            # Canonical phải hội tụ về một gốc: tự trỏ hoặc vòng
            # A->B->A (kể cả qua dòng xóa mềm) làm điểm chuẩn
            # không còn là gốc. Đi theo chuỗi canonical hiện có;
            # chạm chính điểm đang sửa hoặc lặp lại một id là vòng.
            seen: set[str] = set()
            cursor: str | None = canonical
            while cursor:
                if cursor == self_id or cursor in seen:
                    raise ValidationError(
                        "điểm ngữ pháp chuẩn tạo vòng lặp "
                        f"canonical tại {cursor}",
                        reason="grammar_canonical_cycle",
                    )
                seen.add(cursor)
                row = await self._grammar_points.get_by_id(
                    cursor,
                    include_deleted=True,
                    include_inactive=True,
                )
                cursor = (
                    row.canonical_point_id if row is not None else None
                )
        foundation_ids = extras.get("foundation_ids")
        if foundation_ids is not None:
            foundation_ids = list(dict.fromkeys(foundation_ids))
            extras["foundation_ids"] = foundation_ids
            if foundation_ids:
                alive = {
                    row.id
                    for row in await self._foundations.get_many_by_ids(
                        foundation_ids,
                        include_deleted=True,
                        include_inactive=True,
                    )
                }
                for foundation_id in foundation_ids:
                    if foundation_id not in alive:
                        raise NotFoundError(
                            "không có kiến thức nền "
                            f"{foundation_id}",
                            reason="grammar_foundation_not_found",
                        )

    @atomic
    async def create_grammar_point(self, **fields) -> GrammarPoint:
        # Tag/nguồn trong extras kiểm trước rồi insert (unique
        # name/slug/title): thua race thì thử lại một lần, lần hai
        # liên kết tag/nguồn người thắng thay vì 500.
        return await self._integrity_race_safe(
            lambda: self._create_grammar_point_once(**dict(fields))
        )

    async def _create_grammar_point_once(
        self, **fields
    ) -> GrammarPoint:
        extras = self._pop_grammar_extras(fields)
        if not all(fields.get(k) for k in ("title", "pattern",
                                           "usage")):
            raise ValidationError(
                "tiêu đề, mẫu và cách dùng ngữ pháp "
                "không được trống",
                reason="grammar_field_empty",
            )
        await self._validate_grammar_links(fields, extras)
        course_id = await self._grammar_course_id(
            fields["lesson_id"], fields.pop("course_id", None)
        )
        fields.setdefault("is_deleted", False)
        # Audit đợt 7: tạo trùng hệt mọi trường lõi trong cùng bài
        # (double-click/retry/approve lại, không extras) trả điểm
        # cũ idempotent thay tạo dòng + audit + cache churn mới.
        # Quét dedupe không khóa thì hai lượt song song cùng nội
        # dung đều thấy trống và tạo hai dòng trùng (không unique
        # nội dung chốt): khóa theo bài trước khi quét, lượt thua
        # chờ người thắng commit rồi dedupe trả dòng người thắng.
        if not extras and not fields["is_deleted"]:
            await self._grammar_points.lock_create(
                fields["lesson_id"]
            )
            exact_keys = (
                "lesson_id", "title", "pattern", "usage",
                "examples", "url", "canonical_point_id",
                "meaning_vi", "formula", "notes", "sort_order",
                "search_keywords",
            )
            defaults = {"examples": [], "sort_order": 0}
            offset = 0
            while True:
                page = await self._grammar_points.list_by_lesson(
                    fields["lesson_id"], offset=offset, limit=500)
                for existing in page:
                    if existing.is_deleted:
                        continue
                    if all(
                        (
                            getattr(existing, key, None)
                            if getattr(existing, key, None) is not None
                            else defaults.get(key)
                        )
                        == fields.get(key, defaults.get(key))
                        for key in exact_keys
                    ):
                        existing._kho_noop = True
                        return existing
                if len(page) < 500:
                    break
                offset += len(page)
        point = GrammarPoint(
            id=f"g-{uuid4()}",
            course_id=course_id,
            edited_at=datetime.now(timezone.utc),
            **fields,
        )
        await self._grammar_points.add(point)
        if extras:
            await self._grammar_points.replace_grammar_extras(
                point, **extras
            )
        point._kho_noop = False
        return point

    @atomic
    async def update_grammar_point(
        self, grammar_point_id: str, **fields
    ) -> GrammarPoint:
        return await self._integrity_race_safe(
            lambda: self._update_grammar_point_once(
                grammar_point_id, **dict(fields)
            )
        )

    async def _update_grammar_point_once(
        self, grammar_point_id: str, **fields
    ) -> GrammarPoint:
        point = await self._grammar_points.get_by_id(
            grammar_point_id,
            include_deleted=True,
            include_inactive=True,
        )
        if point is None:
            raise NotFoundError(
                f"không có điểm ngữ pháp {grammar_point_id}"
            )
        extras = self._pop_grammar_extras(fields)
        await self._validate_grammar_links(
            fields, extras, self_id=grammar_point_id
        )
        course_id = fields.pop("course_id", None)
        lesson_id = fields.get("lesson_id") or point.lesson_id
        new_course_id = await self._grammar_course_id(
            lesson_id, course_id
        )
        # Audit đợt 7: PATCH cùng giá trị (không extras) là no-op
        # thật — không bump edited_at/delta churn, router bỏ qua
        # audit + tái kiểm cache theo cờ _kho_noop.
        if not extras and new_course_id == point.course_id and all(
            value is None or getattr(point, key, None) == value
            for key, value in fields.items()
        ):
            point._kho_noop = True
            return point
        point._kho_noop = False
        point.course_id = new_course_id
        for key, value in fields.items():
            if value is not None:
                setattr(point, key, value)
        point.edited_at = datetime.now(timezone.utc)
        await self._grammar_points.update(point)
        if extras:
            await self._grammar_points.replace_grammar_extras(
                point, **extras
            )
        return point

    @atomic
    async def delete_grammar_point(
        self, grammar_point_id: str
    ) -> GrammarPoint:
        # Khóa dòng: bấm đúp xóa mềm song song thì lượt thua chờ
        # người thắng commit, dòng đã xóa mềm bị lọc như đường
        # tuần tự (NotFound) thay vì xóa/audit lần hai.
        point = await self._grammar_points.get_by_id(
            grammar_point_id, include_inactive=True, for_update=True
        )
        if point is None:
            raise NotFoundError(
                f"không có điểm ngữ pháp {grammar_point_id}"
            )
        point._kho_noop = False
        point.edited_at = self._next_edited_at(point.edited_at)
        await self._grammar_points.delete(point)
        return point

    # -- Admin quản trị kiến thức nền (Đ15) ------------------------------


    _FOUNDATION_FIELDS = {
        "topic", "content", "example", "group_name", "slug",
        "summary", "tags", "level", "sort_order", "search_keywords",
        "is_deleted",
    }

    @staticmethod
    def _clean_foundation_fields(fields: dict) -> dict:
        unknown = set(fields) - DefaultCatalogService._FOUNDATION_FIELDS
        if unknown:
            raise ValidationError(
                f"trường kiến thức nền không hợp lệ: {sorted(unknown)}"
            )
        out = dict(fields)
        # Ký tự định dạng vô hình/bidi (Cf) trong văn bản kiến
        # thức nền: topic/content toàn Cf truthy nên qua kiểm
        # trống thành bản trắng, bidi đảo chiều hiển thị nội
        # dung, group_name/tag/search_keywords chứa Cf tách
        # nhóm/tag dedupe/khóa tìm kiếm khỏi bản sạch. Chặn
        # trước mọi mutation như văn bản ngữ pháp (#873).
        def _reject_cf(value) -> None:
            if value is not None and has_format_chars(str(value)):
                raise ValidationError(
                    "văn bản kiến thức nền không được chứa ký tự "
                    "định dạng vô hình/bidi",
                    reason="foundation_format_chars",
                )

        for key in ("topic", "content", "example", "group_name",
                    "slug", "summary", "search_keywords"):
            _reject_cf(out.get(key))
        if isinstance(out.get("tags"), (list, tuple)):
            for raw in out["tags"]:
                _reject_cf(raw)
        for key in ("topic", "content", "example", "group_name",
                    "slug", "summary", "search_keywords", "level"):
            if out.get(key) is not None:
                out[key] = str(out[key]).strip() or None
        # Slug/tags/group_name là khóa so trùng/nhóm: chuẩn hóa NFC
        # như tag/nguồn ngữ pháp, nếu không slug NFD bị từ chối
        # (ký tự kết hợp không isalnum) dù dạng NFC hợp lệ, tags
        # NFD+NFC lọt dedupe và group_name tách hai nhóm. Trường
        # văn bản topic/content/example/summary/search_keywords
        # cũng NFC như trường văn bản ngữ pháp, nếu không cùng một
        # nội dung lưu hai dạng NFD/NFC tùy máy Admin gửi (topic
        # còn là group_name mặc định khi không gửi group_name).
        for key in ("topic", "content", "example", "summary",
                    "search_keywords", "group_name", "slug"):
            if out.get(key) is not None:
                out[key] = unicodedata.normalize("NFC", out[key])
        if out.get("slug") is not None:
            slug = out["slug"].lower()
            if len(slug) > 120 or not all(
                c.isalnum() or c in "-_" for c in slug
            ):
                raise ValidationError("slug chỉ gồm chữ thường, số, - và _")
            out["slug"] = slug
        if out.get("level") is not None:
            level = out["level"].upper()
            if level not in ("A1", "A2"):
                raise ValidationError("level chỉ nhận A1 hoặc A2")
            out["level"] = level
        if out.get("tags") is not None:
            if not isinstance(out["tags"], (list, tuple)):
                raise ValidationError("tags phải là mảng chuỗi")
            tags = []
            for t in out["tags"]:
                t = unicodedata.normalize(
                    "NFC", str(t).strip()
                ).lower()
                if t and t not in tags:
                    tags.append(t)
            out["tags"] = tags
        if out.get("sort_order") is not None:
            out["sort_order"] = int(out["sort_order"])
        return out

    async def _check_foundation_slug(self, slug, exclude_id=None):
        if not slug:
            return
        # Audit đợt 7: tra slug bằng unique index thay quét
        # list_foundations 2 lần (sống + xóa mềm) mỗi ghi có slug.
        row = await self._foundations.get_by_slug(slug)
        if row is not None and row.id != exclude_id:
            raise ValidationError("slug kiến thức nền đã tồn tại")

    @staticmethod
    def _next_edited_at(prev):
        from datetime import timedelta

        now = datetime.now(timezone.utc)
        if prev is not None and prev >= now:
            return prev + timedelta(milliseconds=1)
        return now

    async def _integrity_race_safe(self, factory):
        """Chạy ghi catalog, thua race unique thì chạy lại 1 lần.

        Slug có unique index một phần; hai Admin/bấm đúp cùng tạo
        một slug (hoặc sửa sang slug người khác vừa lấy) đều qua
        kiểm trước, insert/update thua race ném IntegrityError thô
        -> 500 (cùng lớp bug race #943-#950, 16/12/2026). Người
        thắng đã commit mới gây được lỗi unique, nên rollback rồi
        chạy lại đúng một lần: dedupe trùng hệt trả dòng người
        thắng idempotent, slug trùng nội dung khác bị
        _check_foundation_slug chặn ValidationError như đường
        thường. Savepoint caller (manager_defer_commit) không
        rollback toàn cục, ném lại để caller quyết. Lần hai vẫn
        IntegrityError thì ném tiếp, không lặp vô hạn.
        """
        try:
            return await factory()
        except IntegrityError:
            defer = bool(
                getattr(self._session, "info", {}).get(
                    "manager_defer_commit"
                )
            )
            if defer:
                raise
            await self._rollback()
            return await factory()

    @atomic
    async def create_foundation(
        self, *, is_admin: bool = False, **fields
    ) -> GrammarFoundation:
        return await self._integrity_race_safe(
            lambda: self._create_foundation_once(
                is_admin=is_admin, **dict(fields)
            )
        )

    async def _create_foundation_once(
        self, *, is_admin: bool = False, **fields
    ) -> GrammarFoundation:
        if not is_admin:
            raise ForbiddenError("chỉ admin mới thêm được kiến thức nền")
        fields = self._clean_foundation_fields(fields)
        fields.pop("is_deleted", None)
        topic = fields.get("topic")
        content = fields.get("content")
        if not topic or not content:
            raise ValidationError("chủ đề và nội dung không được trống")
        if len(topic) > 100:
            raise ValidationError("chủ đề tối đa 100 ký tự")
        # Không gửi group_name thì mặc định = topic (song song
        # grammar course_id; lọc theo group khớp ngay, /groups
        # không phải fallback).
        if not fields.get("group_name"):
            fields["group_name"] = topic
        fields.setdefault("tags", [])
        fields.setdefault("sort_order", 0)
        # Audit đợt 7: tạo trùng hệt mọi trường (double-click/
        # retry/approve lại) trả dòng cũ idempotent, không tạo
        # dòng + audit + cache churn mới; slug trùng nhưng nội
        # dung khác vẫn chặn ở _check_foundation_slug dưới.
        # Quét dedupe không khóa thì hai lượt song song cùng nội
        # dung đều thấy trống và tạo hai dòng trùng (không slug
        # thì không unique nào chốt): khóa theo slug/chủ đề trước
        # khi quét, lượt thua chờ người thắng commit rồi dedupe
        # trả dòng người thắng.
        await self._foundations.lock_create(
            fields.get("slug") or topic
        )
        exact_keys = (
            "topic", "content", "example", "group_name", "slug",
            "summary", "tags", "level", "sort_order",
            "search_keywords",
        )
        candidates = []
        if fields.get("slug"):
            by_slug = await self._foundations.get_by_slug(
                fields["slug"])
            candidates = [by_slug] if by_slug is not None else []
        else:
            candidates = await self._foundations.list_by_topic(
                topic, limit=500)
        for existing in candidates:
            if existing is None or existing.is_deleted:
                continue
            if all(
                getattr(existing, key, None) == fields.get(key)
                for key in exact_keys
            ):
                existing._kho_noop = True
                return existing
        await self._check_foundation_slug(fields.get("slug"))
        row = GrammarFoundation(
            id=uuid4(),
            edited_at=datetime.now(timezone.utc),
            **fields,
        )
        await self._foundations.add(row)
        row._kho_noop = False
        return row

    @atomic
    async def update_foundation(
        self,
        *,
        foundation_id: UUID,
        is_admin: bool = False,
        **fields,
    ) -> GrammarFoundation:
        return await self._integrity_race_safe(
            lambda: self._update_foundation_once(
                foundation_id=foundation_id,
                is_admin=is_admin,
                **dict(fields),
            )
        )

    async def _update_foundation_once(
        self,
        *,
        foundation_id: UUID,
        is_admin: bool = False,
        **fields,
    ) -> GrammarFoundation:
        if not is_admin:
            raise ForbiddenError("chỉ admin mới sửa được kiến thức nền")
        row = await self._foundations.get_by_id(
            foundation_id, include_deleted=True
        )
        if row is None:
            raise NotFoundError(f"không có kiến thức nền {foundation_id}")
        fields = self._clean_foundation_fields(fields)
        for key in ("topic", "content"):
            if key in fields and not fields[key]:
                raise ValidationError("chủ đề và nội dung không được trống")
        if fields.get("topic") and len(fields["topic"]) > 100:
            raise ValidationError("chủ đề tối đa 100 ký tự")
        # Audit đợt 7: PATCH cùng giá trị là no-op thật — không
        # bump edited_at (delta churn mọi client), router bỏ qua
        # audit + tái kiểm cache theo cờ _kho_noop.
        effective = {
            key: value
            for key, value in fields.items()
            if not (
                value is None
                and key in ("topic", "content", "tags",
                            "sort_order", "is_deleted")
            )
        }
        if all(
            getattr(row, key, None) == value
            for key, value in effective.items()
        ):
            row._kho_noop = True
            return row
        row._kho_noop = False
        if "slug" in fields:
            await self._check_foundation_slug(
                fields["slug"], exclude_id=foundation_id
            )
        snapshot = {
            key: getattr(row, key, None) for key in effective
        }
        snapshot["edited_at"] = row.edited_at
        for key, value in effective.items():
            setattr(row, key, value)
        row.edited_at = self._next_edited_at(row.edited_at)
        try:
            await self._foundations.update(row)
        except IntegrityError:
            # Rollback DB thật expire object, nhưng khôi phục tường
            # minh để lần chạy lại thấy giá trị cũ và kiểm slug
            # lại từ đầu thay vì tưởng PATCH cùng giá trị no-op.
            for key, value in snapshot.items():
                setattr(row, key, value)
            raise
        return row

    @atomic
    async def delete_foundation(
        self, *, foundation_id: UUID, is_admin: bool = False
    ) -> GrammarFoundation:
        if not is_admin:
            raise ForbiddenError("chỉ admin mới xóa được kiến thức nền")
        # Khóa dòng như delete_grammar_point: lượt thua xóa mềm
        # song song nhận NotFound như tuần tự, không audit hai lần.
        row = await self._foundations.get_by_id(
            foundation_id, for_update=True
        )
        if row is None:
            raise NotFoundError(f"không có kiến thức nền {foundation_id}")
        row._kho_noop = False
        row.edited_at = self._next_edited_at(row.edited_at)
        await self._foundations.delete(row)
        return row

    async def get_foundation(
        self, foundation_id: UUID
    ) -> GrammarFoundation:
        row = await self._foundations.get_by_id(foundation_id)
        if row is None or getattr(row, "is_public", True) is False:
            raise NotFoundError(f"không có kiến thức nền {foundation_id}")
        return row

    async def list_foundations(
        self,
        *,
        is_deleted: bool | None = None,
        offset: int = 0,
        limit: int | None = None,
        group_name: str | None = None,
        level: str | None = None,
        tag: str | None = None,
        q: str | None = None,
        public_only: bool = False,
    ) -> tuple[list[GrammarFoundation], int]:
        if offset < 0:
            raise ValidationError("offset không được âm")
        if limit is not None and limit < 0:
            raise ValidationError("limit không được âm")
        q_norm = normalize_search_text(q).strip() if q else None
        tag_norm = normalize_search_text(tag).strip() if tag else None
        group_norm = (
            normalize_search_text(group_name).strip()
            if group_name
            else None
        )
        # Level ghi canonical strip + upper (A1/A2) o
        # _clean_foundation_fields; loc cung strip + upper, toan
        # khoang trang coi nhu khong loc nhu q/tag/group_name.
        level_norm = level.strip().upper() if level else None
        matches: list[GrammarFoundation] = []
        # Audit đợt 5: đường công khai phục vụ từ RAM cache (preload
        # only_public chưa xóa) thay quét DB toàn bảng mỗi request;
        # Admin/slug-check (public_only=False) giữ DB để thấy cả
        # dòng ẩn/xóa mềm. Cache chưa sẵn thì fallback DB như cũ.
        source_rows = None
        if public_only and await self._use_cache():
            cache = self._cache
            if cache is not None and cache.available:
                source_rows = list(cache.foundations.values())
        page = 0
        while True:
            if source_rows is not None:
                rows = source_rows
            else:
                rows = await self._foundations.list(
                    offset=page * _PAGE,
                    limit=_PAGE,
                    include_deleted=True,
                )
            if not rows:
                break
            for row in rows:
                if is_deleted is None:
                    if row.is_deleted:
                        continue
                elif bool(row.is_deleted) != is_deleted:
                    continue
                if group_norm and normalize_search_text(
                    getattr(row, "group_name", None)
                ).strip() != group_norm:
                    continue
                if level_norm and getattr(row, "level", None) != level_norm:
                    continue
                row_tags = getattr(row, "tags", None) or []
                if tag_norm and tag_norm not in [
                    normalize_search_text(t).strip() for t in row_tags
                ]:
                    continue
                if public_only and not getattr(row, "is_public", True):
                    continue
                if q_norm and not search_text_matches(
                    q_norm,
                    row.topic,
                    getattr(row, "summary", None),
                    getattr(row, "search_keywords", None),
                    " ".join(str(t) for t in row_tags),
                ):
                    continue
                matches.append(row)
            if source_rows is not None or len(rows) < _PAGE:
                break
            page += 1
        matches.sort(
            key=lambda r: (
                getattr(r, "group_name", None) or "",
                getattr(r, "sort_order", 0) or 0,
                r.topic,
            )
        )
        total = len(matches)
        if limit is None:
            return matches[offset:], total
        return matches[offset : offset + limit], total

    async def list_characters(
        self,
        character_type: str | None,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[WrittenCharacter]:
        if character_type is None:
            return await self._characters.list(
                offset=offset, limit=limit, only_public=True
            )
        return await self._characters.list_by_type(
            character_type, offset=offset, limit=limit, only_public=True
        )

    async def list_kanji(
        self,
        *,
        stroke_count: int | None = None,
        min_strokes: int | None = None,
        max_strokes: int | None = None,
        include_stroke_data: bool = False,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[dict]:
        rows, _total = await self.list_kanji_page(
            stroke_count=stroke_count,
            min_strokes=min_strokes,
            max_strokes=max_strokes,
            include_stroke_data=include_stroke_data,
            limit=limit,
            offset=offset,
        )
        return rows

    async def list_kanji_page(
        self,
        *,
        stroke_count: int | None = None,
        min_strokes: int | None = None,
        max_strokes: int | None = None,
        include_stroke_data: bool = False,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """Một trang kanji + tổng số chữ khớp bộ lọc số nét.

        Phân trang cắt SAU khi lọc số nét nên `total` là tổng của
        tập đã lọc; các trang không trùng và gộp lại đủ tập.
        `limit=None` trả toàn bộ từ `offset` (tương thích cũ).
        """
        rows = await self._list_kanji_all(
            stroke_count=stroke_count,
            min_strokes=min_strokes,
            max_strokes=max_strokes,
            include_stroke_data=include_stroke_data,
        )
        total = len(rows)
        if limit is None:
            return rows[offset:], total
        return rows[offset : offset + limit], total

    async def _list_kanji_all(
        self,
        *,
        stroke_count: int | None = None,
        min_strokes: int | None = None,
        max_strokes: int | None = None,
        include_stroke_data: bool = False,
    ) -> list[dict]:
        # Danh sách đầy đủ kèm strokes/course/lesson_name, lọc số
        # nét phía backend (Giám đốc giao 11/12). Tập chưa lọc lấy
        # từ cache kết quả phía server khi RAM cache sẵn (dựng 1
        # lần theo version catalog — xem catalog_cache), lọc/cắt
        # trang chạy trên bản sao dict nên không làm bẩn cache.
        rows = await self._kanji_rows_all()
        result = []
        for row in rows:
            count = row["stroke_count_value"]
            if stroke_count is not None and count != stroke_count:
                continue
            if min_strokes is not None and count < min_strokes:
                continue
            if max_strokes is not None and count > max_strokes:
                continue
            copied = dict(row)
            if not include_stroke_data:
                copied["stroke_data"] = None
            result.append(copied)
        return result

    async def _kanji_rows_all(self) -> list[dict]:
        """Toàn bộ kanji đã dựng (chưa lọc số nét, kèm stroke_data).

        RAM cache sẵn: tái kiểm tra lười trước (nhóm lệch bị reload
        + kết quả cũ hết hiệu lực), trúng cache kết quả theo version
        thì trả ngay không quét DB/tính lại; trượt thì dựng từ RAM
        (kanji_table + words/occurrences/lessons/courses) rồi lưu
        theo khóa version hiện tại. Cache chưa sẵn/lỗi: đọc DB như
        cũ (không lưu cache kết quả)."""
        cache = self._cache
        if cache is not None and cache.available:
            await self._cache_versions()
            if cache.available:
                key = cache.kanji_rows_key()
                if key is not None:
                    hit = cache.get_kanji_rows(key)
                    if hit is not None:
                        return hit
                    rows = self._build_kanji_rows(
                        list(cache.kanji_table.values()),
                        words=list(cache.words.values()),
                        occurrences=list(cache.occurrences.values()),
                        lessons=cache.lessons,
                        courses=cache.courses,
                    )
                    cache.store_kanji_rows(key, rows)
                    return rows
        rows = await self._page(
            lambda o, l: self._kanji.list(
                offset=o, limit=l, only_public=True
            )
        )
        if cache is not None and cache.available:
            words = list(cache.words.values())
            occurrences = list(cache.occurrences.values())
            lessons = cache.lessons
            courses = cache.courses
        else:
            words = await self._page(
                lambda o, l: self._words.list(
                    offset=o, limit=l, only_public=True
                )
            )
            occurrences = await self._page(
                lambda o, l: self._occurrences.list(
                    offset=o, limit=l, only_public=True
                )
            )
            lessons = {
                row.id: row
                for row in await self._page(
                    lambda o, l: self._lessons.list(
                        offset=o, limit=l, only_public=True
                    )
                )
            }
            courses = {
                row.id: row
                for row in await self._page(
                    lambda o, l: self._courses.list(
                        offset=o, limit=l, only_public=True
                    )
                )
            }
        return self._build_kanji_rows(
            rows,
            words=words,
            occurrences=occurrences,
            lessons=lessons,
            courses=courses,
        )

    @staticmethod
    def _build_kanji_rows(rows, *, words, occurrences, lessons, courses):
        """Dựng dict kanji + course/lesson suy ra từ từ liên kết —
        logic duy nhất cho cả đường RAM cache lẫn đường DB."""
        word_lesson = {}
        for occ in occurrences:
            word_lesson.setdefault(occ.word_id, occ.lesson_id)
        char_lesson: dict[str, object] = {}
        for word in words:
            lesson_id = word_lesson.get(word.id)
            if lesson_id is None:
                continue
            for ch in word.written_form or "":
                char_lesson.setdefault(ch, lesson_id)
        result = []
        for row in rows:
            strokes = []
            if isinstance(row.stroke_data, dict):
                strokes = list(row.stroke_data.get("p") or [])
            lesson_id = char_lesson.get(row.character)
            lesson = lessons.get(lesson_id) if lesson_id else None
            course = (
                courses.get(lesson.course_id) if lesson else None
            )
            result.append(
                {
                    "id": row.id,
                    "character": row.character,
                    "on_reading": row.on_reading,
                    "kun_reading": row.kun_reading,
                    "meaning": row.meaning,
                    "han_viet": row.han_viet,
                    "han_viet_meaning": getattr(row, "han_viet_meaning", None),
                    "stroke_data": row.stroke_data,
                    "stroke_count_value": len(strokes),
                    "course": (course.code or course.name) if course else None,
                    "course_id": course.id if course else None,
                    "lesson_name": lesson.name if lesson else None,
                    "lesson_id": lesson.id if lesson else None,
                }
            )
        return result

    async def get_character(
        self, character: str
    ) -> WrittenCharacter | None:
        # Chuan hoa khoa tra cuu nhu duong ghi cap tu (#811/#812):
        # truy van thua khoang trang hai dau hoac dang NFD (ka +
        # dakuten ket hop) van khop ky tu viet dang NFC.
        return await self._characters.get_by_character(
            unicodedata.normalize("NFC", character.strip()),
            only_public=True,
        )

    async def list_characters_of_lesson(
        self, lesson_id: UUID
    ) -> list[WrittenCharacter]:
        # RAM nét bài (Giám đốc duyệt 11/12): cache sẵn thì trả
        # ngay không query DB xa, chưa sẵn thì fallback DB.
        cache = self._cache
        if cache is not None and cache.available:
            rows = cache.lesson_characters(lesson_id)
            if rows is not None:
                return rows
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
        versions = await self.get_versions()
        if self._cache is not None and self._cache.available:
            # Bước 2: phần Kho từ RAM — dict giữ thứ tự chèn lúc
            # preload (= thứ tự quét DB) nên thứ tự dòng như đường DB.
            cache = self._cache
            return PublicCatalog(
                courses=list(cache.courses.values()),
                lessons=list(cache.lessons.values()),
                words=list(cache.words.values()),
                occurrences=list(cache.occurrences.values()),
                grammar_points=list(cache.grammar_points.values()),
                versions=versions,
            )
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
            versions=versions,
        )

    async def get_versions(self) -> CatalogVersions:
        # Bước 2: versions từ RAM + tái kiểm tra lười (§5.3C) —
        # chỉ khi cache sẵn; chưa sẵn/lỗi thì đọc DB như cũ.
        if await self._use_cache():
            versions = await self._cache_versions()
            if versions is not None:
                return versions
        return await compute_catalog_versions(
            courses=self._courses,
            lessons=self._lessons,
            words=self._words,
            occurrences=self._occurrences,
            grammar_points=self._grammar_points,
            kanji=self._kanji,
            foundations=self._foundations,
            written_characters=self._characters,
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
        if self._cache is not None:
            # Bước 2: delta tính TRONG RAM — get_versions() đã chờ
            # preload + tái kiểm tra lười nên cache.versions mới.
            await self.get_versions()
            if self._cache.available:
                return compute_catalog_delta_from_cache(
                    self._cache, since=since, now=now
                )
        return await compute_catalog_delta(
            courses=self._courses,
            lessons=self._lessons,
            words=self._words,
            only_public=True,
            occurrences=self._occurrences,
            grammar_points=self._grammar_points,
            kanji=self._kanji,
            foundations=self._foundations,
            written_characters=self._characters,
            since=since,
            now=now,
        )

    @staticmethod
    async def _page(fetch) -> list:
        # Quét toàn bộ theo trang 500 — giống SyncService._page.
        # Perf (11/12): dừng khi batch nhỏ hơn cỡ trang — batch
        # thiếu nghĩa là hết dòng, khỏi fetch thêm 1 lần rỗng cuối
        # (tiết kiệm 1 query/bảng). Ngoại lệ: bảng có đúng bội số
        # của 500 dòng thì batch cuối đúng 500, vẫn fetch thêm 1 lần
        # để xác nhận hết — không tránh được.
        result: list = []
        offset = 0
        while True:
            batch = await fetch(offset, _PAGE)
            if not batch:
                break
            result.extend(batch)
            offset += len(batch)
            if len(batch) < _PAGE:
                break
        return result
