"""RAM cache dữ liệu chung — Kế hoạch cache server, bước 1 (khung + preload).

Bước 1 CHỈ dựng khung + tải dữ liệu lúc startup — chưa có endpoint nào
đọc từ cache (bước 2 mới đổi ruột endpoint sang RAM), chưa có
write-through (bước 3), chưa có tái kiểm tra 60s (bước 3).

Thiết kế (kế hoạch §5.1/§5.2/§3.4):
- ``CatalogCache`` giữ toàn bộ dữ liệu chung trong RAM: dict theo nhóm +
  version từng nhóm + cờ ``ready`` + ``asyncio.Lock`` cho reload.
- CHỈ chứa dữ liệu chung CÔNG KHAI (``is_public=true`` theo Q2/V10) —
  dòng nháp không vào cache; dữ liệu user (custom words / progress /
  states) KHÔNG vào cache.
- Mỗi nhóm lưu cả 2 dạng: ORM (để tính delta — cần ``edited_at`` /
  ``is_deleted`` / ``is_public`` mà schema ``*Out`` không có) + bản
  Pydantic ``*Out`` đã serialize sẵn (``model_dump(mode="json")``) để
  bước 2 trả response nhanh. Kanji + foundations chưa có schema ``*Out``
  nên bước 1 chỉ lưu ORM cho 2 nhóm này.
- Preload tải lần lượt theo thứ tự §3.4 (courses → lessons → words →
  occurrences → written characters (chỉ ký tự dùng ≥1 lần) → grammar →
  foundations → kanji (bảng riêng)). Bảng chữ cái + ký tự kanji KHÔNG
  tải riêng — là view lọc trên written characters đã tải.
- Preload nạp vào dict TẠM rồi mới hoán đổi vào cache dưới lock khi
  toàn bộ thành công — lần tải lỗi không để lại dữ liệu nửa vời.
- Preload chạy nền (background task) từ lifespan: bước 1 chưa có
  endpoint nào cần chờ cache nên app khởi động ngay, không chặn vì
  preload; ``wait_ready(timeout=30s)`` đã dựng sẵn cho bước 2 (endpoint
  đọc từ cache sẽ chờ ``ready``). Lệch khỏi chữ §5.2 (preload đồng bộ
  trong lifespan) vì 2 lý do: (1) bước 1 không có endpoint nào đọc
  cache nên không có gì cần chờ lúc startup; (2) preload đồng bộ sẽ
  chạy lại ở MỖI lần ``TestClient`` mở app trong suite test (mỗi test
  một lifespan) — khi DB không có thì mỗi lần mất 3 lần retry × 5s
  chờ, suite chậm đi hàng chục phút. Chạy nền thì startup trả ngay,
  task lỗi chỉ log rồi fallback "không cache".
- Fallback khi preload lỗi: retry tối đa 3 lần, cách nhau 5s; hết
  retry vẫn lỗi → app vẫn chạy ở chế độ "không cache" (endpoint vẫn
  đọc DB như hiện tại vì bước 1 chưa đổi ruột), log ERROR, ``/health``
  trả thêm trường ``catalog_cache: "unavailable"``.

Version 3 nhóm chưa có trong ``CatalogVersions`` (5 nhóm cũ):
- ``written_characters`` không có ``edited_at``/``created_at`` —
  version là SHA-256 nội dung (danh sách id đã sắp xếp + count),
  đúng phương án dự phòng §3.3(i) — CHỈ bảng này được dùng hash.
- ``kanji`` + ``grammar_foundations`` KHÔNG dùng hash (quyết Q8) —
  version là EPOCH + count cho tới khi migration V11 thêm
  ``edited_at`` rồi tính timestamp-max như các nhóm khác.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.models import (
    Course,
    GrammarFoundation,
    GrammarPoint,
    Kanji,
    Lesson,
    Word,
    WordOccurrence,
    WrittenCharacter,
)
from app.schemas import (
    CourseOut,
    GrammarPointOut,
    LessonOut,
    WordOccurrenceOut,
    WordOut,
    WrittenCharacterOut,
)
from .catalog_versions import (
    EPOCH,
    CatalogVersions,
    compute_catalog_versions,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from sqlalchemy.ext.asyncio import AsyncSession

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

_log = logging.getLogger("marubatsu.catalog_cache")

_PAGE = 500
PRELOAD_MAX_ATTEMPTS = 3
PRELOAD_RETRY_DELAY_SECONDS = 5.0
WAIT_READY_TIMEOUT_SECONDS = 30.0


@dataclass(frozen=True)
class ExtraGroupVersion:
    """Version + số lượng của một nhóm Kho chưa có trong
    ``CatalogVersions`` (5 nhóm cũ).

    ``version`` là datetime (timestamp-max) khi nhóm có ``edited_at``,
    hoặc str (SHA-256 nội dung) khi nhóm chưa có cột thời gian — chỉ
    ``written_characters`` được dùng hash (§3.3(i)); ``kanji`` +
    ``grammar_foundations`` KHÔNG dùng hash (quyết Q8) nên version là
    EPOCH cho tới khi migration V11 thêm ``edited_at``.
    """

    version: datetime | str
    count: int


@dataclass(frozen=True)
class PreloadResult:
    """Kết quả một lần preload thành công — để log + test."""

    counts: dict[str, int]
    durations: dict[str, float]
    total_seconds: float


def _content_hash(ids: list[str], count: int) -> str:
    """SHA-256 của danh sách id đã sắp xếp + count (§3.3(i)) —
    đổi khi thêm/bớt dòng, ổn định qua restart (không dùng mốc giờ)."""
    payload = "\n".join(sorted(ids) + [f"count={count}"])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class CatalogCache:
    """Toàn bộ dữ liệu chung trong RAM (cấu trúc §5.1)."""

    def __init__(self) -> None:
        # -- Dữ liệu ORM (nguồn thật để tính delta ở bước 2) --------
        self.courses: dict[UUID, Course] = {}
        self.lessons: dict[UUID, Lesson] = {}
        self.words: dict[UUID, Word] = {}
        self.deleted_word_ids: set[UUID] = set()
        self.occurrences: dict[UUID, WordOccurrence] = {}
        self.by_word: dict[UUID, list[UUID]] = {}
        self.grammar_points: dict[str, GrammarPoint] = {}
        self.deleted_grammar_ids: set[str] = set()
        self.written_characters: dict[UUID, WrittenCharacter] = {}
        self.foundations: dict[UUID, GrammarFoundation] = {}
        self.kanji_table: dict[UUID, Kanji] = {}
        # -- Bản *Out serialize sẵn (bước 2 trả response nhanh) ------
        self.courses_json: dict[UUID, dict] = {}
        self.lessons_json: dict[UUID, dict] = {}
        self.words_json: dict[UUID, dict] = {}
        self.occurrences_json: dict[UUID, dict] = {}
        self.grammar_points_json: dict[str, dict] = {}
        self.written_characters_json: dict[UUID, dict] = {}
        # Kanji + foundations chưa có schema *Out nên bước 1 chỉ lưu
        # ORM cho 2 nhóm này (bước 2 thêm schema khi cần trả qua API).
        # -- Version ---------------------------------------------------
        self.versions: CatalogVersions | None = None
        self.extra_versions: dict[str, ExtraGroupVersion] = {}
        # -- Trạng thái: "loading" | "ready" | "unavailable" ----------
        self.status: str = "loading"
        self._ready: asyncio.Event = asyncio.Event()
        self._lock: asyncio.Lock = asyncio.Lock()
        self.preload_durations: dict[str, float] = {}
        self.preload_total_seconds: float = 0.0

    @property
    def available(self) -> bool:
        """Cache có dữ liệu dùng được không (preload thành công)."""
        return self.status == "ready"

    async def wait_ready(
        self, timeout: float = WAIT_READY_TIMEOUT_SECONDS
    ) -> bool:
        """Chờ preload xong (bước 2 dùng cho endpoint đọc từ cache) —
        True khi ready trong timeout, False khi hết timeout."""
        if self._ready.is_set():
            return True
        try:
            await asyncio.wait_for(self._ready.wait(), timeout=timeout)
            return True
        except TimeoutError:
            return False

    def mark_unavailable(self, reason: str) -> None:
        """Đánh dấu preload thất bại hẳn — app chạy chế độ "không
        cache" (§5.2); endpoint vẫn đọc DB như cũ (bước 1 chưa đổi
        ruột nên không có gì khác)."""
        self.status = "unavailable"
        _log.error(
            "catalog cache unavailable — preload that bai: %s", reason
        )

    def characters_by_type(
        self, character_type: str
    ) -> list[WrittenCharacter]:
        """View lọc trên written characters đã tải (§3.4): bảng chữ
        cái (hiragana/katakana) + ký tự kanji là subset, KHÔNG tải
        riêng — bước 2 dùng khi trả /catalog/characters."""
        return [
            ch
            for ch in self.written_characters.values()
            if ch.character_type == character_type
        ]

    async def preload(
        self,
        *,
        courses: CourseRepository,
        lessons: LessonRepository,
        words: WordRepository,
        occurrences: WordOccurrenceRepository,
        word_characters: WordCharacterRepository,
        characters: WrittenCharacterRepository,
        grammar_points: GrammarPointRepository,
        foundations: GrammarFoundationRepository,
        kanji: KanjiRepository,
    ) -> PreloadResult:
        """Tải toàn bộ dữ liệu chung từ DB vào RAM theo thứ tự §3.4.

        Nạp vào dict TẠM rồi mới hoán đổi vào cache dưới lock khi toàn
        bộ thành công — lần tải lỗi (raise) không động vào dữ liệu cũ
        (lần đầu thì cache vẫn trống ở trạng thái "loading").
        Chỉ lấy dòng công khai (``only_public=True``) — dòng nháp
        không vào cache.
        """
        started = time.monotonic()
        durations: dict[str, float] = {}

        async def _timed(name: str, coro) -> Any:
            group_started = time.monotonic()
            result = await coro
            durations[name] = time.monotonic() - group_started
            return result

        # 1. Khóa — gốc, tải đầu.
        new_courses = {
            row.id: row
            for row in await _timed(
                "courses", _page_all(courses.list, only_public=True)
            )
        }
        # 2. Bài — lessons.course_id → courses.
        new_lessons = {
            row.id: row
            for row in await _timed(
                "lessons", _page_all(lessons.list, only_public=True)
            )
        }
        # 3. Từ — chỉ dòng visible (is_deleted=false); dòng xóa mềm
        # giữ lại id để trả delta (bước 2).
        visible_words: dict[UUID, Word] = {}
        deleted_word_ids: set[UUID] = set()
        for row in await _timed(
            "words",
            _page_all(
                words.list, include_deleted=True, only_public=True
            ),
        ):
            if row.is_deleted:
                deleted_word_ids.add(row.id)
            else:
                visible_words[row.id] = row
        # 4. Occurrences.
        new_occurrences = {
            row.id: row
            for row in await _timed(
                "occurrences",
                _page_all(occurrences.list, only_public=True),
            )
        }
        new_by_word: dict[UUID, list[UUID]] = {}
        for occ in new_occurrences.values():
            new_by_word.setdefault(occ.word_id, []).append(occ.id)
        for occ_ids in new_by_word.values():
            occ_ids.sort()
        # 5. Ký tự viết — chỉ ký tự dùng ≥1 lần: có link
        # word_characters tới ≥1 từ công khai visible đã tải ở bước 3.
        # (Link tới từ đã xóa mềm / từ nháp không tính — cache chỉ
        # chứa dữ liệu chung công khai.)
        used_character_ids: set[UUID] = set()
        for link in await _timed(
            "word_characters", _page_all(word_characters.list)
        ):
            if link.word_id in visible_words:
                used_character_ids.add(link.character_id)
        new_characters = {
            row.id: row
            for row in await _timed(
                "written_characters",
                _page_all(characters.list, only_public=True),
            )
            if row.id in used_character_ids
        }
        # 6. Ngữ pháp — chỉ dòng visible; dòng xóa mềm giữ id để delta.
        visible_grammar: dict[str, GrammarPoint] = {}
        deleted_grammar_ids: set[str] = set()
        for row in await _timed(
            "grammar_points",
            _page_all(
                grammar_points.list,
                include_deleted=True,
                only_public=True,
            ),
        ):
            if row.is_deleted:
                deleted_grammar_ids.add(row.id)
            else:
                visible_grammar[row.id] = row
        # 7. Kiến thức nền — bảng riêng, hiện 0 dòng.
        new_foundations = {
            row.id: row
            for row in await _timed(
                "foundations",
                _page_all(foundations.list, only_public=True),
            )
        }
        # 8. Bảng kanji riêng — hiện 0 dòng (ký tự kanji là view lọc
        # trên written_characters, không tải riêng — xem §3.4).
        new_kanji = {
            row.id: row
            for row in await _timed(
                "kanji_table", _page_all(kanji.list, only_public=True)
            )
        }

        # Version 8 nhóm: COUNT + MAX tổng hợp từ DB (logic
        # cache-delta đã có — MAX tính cả dòng đã xóa mềm nên phải
        # query lại, không tính từ dict đã lọc). V11 đã merge nên
        # kanji + foundations có version thật (timestamp-max);
        # V12 đã merge nên written_characters cũng có version thật
        # (timestamp-max, không dùng hash tạm nữa ở versions);
        # extra_versions bên dưới vẫn giữ EPOCH cho kanji +
        # foundations và hash cho written_characters (bước 1) —
        # bước 2 sẽ đối chiếu lại khi chuyển đọc sang RAM.
        versions = await _timed(
            "versions",
            compute_catalog_versions(
                courses=courses,
                lessons=lessons,
                words=words,
                occurrences=occurrences,
                grammar_points=grammar_points,
                kanji=kanji,
                foundations=foundations,
                written_characters=characters,
                only_public=True,
            ),
        )
        # Version 3 nhóm mới (§3.3/§5.3): written_characters dùng
        # hash nội dung; kanji + foundations là EPOCH cho tới khi
        # migration V11 (Q8) thêm edited_at.
        characters_hash = _content_hash(
            [str(row.id) for row in new_characters.values()],
            len(new_characters),
        )
        extra_versions = {
            "written_characters": ExtraGroupVersion(
                version=characters_hash, count=len(new_characters)
            ),
            "kanji": ExtraGroupVersion(
                version=EPOCH, count=len(new_kanji)
            ),
            "foundations": ExtraGroupVersion(
                version=EPOCH, count=len(new_foundations)
            ),
        }

        # Bản *Out serialize sẵn — 1 lần lúc preload (bước 2 trả
        # response chỉ việc dumps lại).
        new_courses_json = _to_json(new_courses, CourseOut)
        new_lessons_json = _to_json(new_lessons, LessonOut)
        new_words_json = _to_json(visible_words, WordOut)
        new_occurrences_json = _to_json(new_occurrences, WordOccurrenceOut)
        new_grammar_json = _to_json(visible_grammar, GrammarPointOut)
        new_characters_json = _to_json(new_characters, WrittenCharacterOut)

        # Hoán đổi nguyên tử dưới lock — chỉ khi toàn bộ đã xong.
        async with self._lock:
            self.courses = new_courses
            self.lessons = new_lessons
            self.words = visible_words
            self.deleted_word_ids = deleted_word_ids
            self.occurrences = new_occurrences
            self.by_word = new_by_word
            self.grammar_points = visible_grammar
            self.deleted_grammar_ids = deleted_grammar_ids
            self.written_characters = new_characters
            self.foundations = new_foundations
            self.kanji_table = new_kanji
            self.courses_json = new_courses_json
            self.lessons_json = new_lessons_json
            self.words_json = new_words_json
            self.occurrences_json = new_occurrences_json
            self.grammar_points_json = new_grammar_json
            self.written_characters_json = new_characters_json
            self.versions = versions
            self.extra_versions = extra_versions
            self.preload_durations = dict(durations)
            self.preload_total_seconds = time.monotonic() - started
            self.status = "ready"
            self._ready.set()

        counts = {
            "courses": len(new_courses),
            "lessons": len(new_lessons),
            "words": len(visible_words),
            "deleted_word_ids": len(deleted_word_ids),
            "occurrences": len(new_occurrences),
            "written_characters": len(new_characters),
            "grammar_points": len(visible_grammar),
            "deleted_grammar_ids": len(deleted_grammar_ids),
            "foundations": len(new_foundations),
            "kanji_table": len(new_kanji),
        }
        for name, count in counts.items():
            _log.info(
                "preload %s: %d dong trong %.3fs",
                name,
                count,
                durations.get(name, 0.0),
            )
        _log.info(
            "preload xong: %d nhom trong %.3fs",
            len(counts),
            self.preload_total_seconds,
        )
        return PreloadResult(
            counts=counts,
            durations=dict(durations),
            total_seconds=self.preload_total_seconds,
        )


def _to_json(rows: dict, out_model) -> dict:
    """Serialize sẵn 1 nhóm sang dict JSON-ready (bước 2 dùng)."""
    return {
        key: out_model.model_validate(row).model_dump(mode="json")
        for key, row in rows.items()
    }


async def _page_all(fetch, **kwargs) -> list:
    """Quét toàn bộ theo trang 500 — giống CatalogService._page.
    Perf (11/12): dừng khi batch nhỏ hơn cỡ trang — xem
    CatalogService._page (cùng logic, cùng lý do)."""
    result: list = []
    offset = 0
    while True:
        batch = await fetch(offset=offset, limit=_PAGE, **kwargs)
        if not batch:
            break
        result.extend(batch)
        offset += len(batch)
        if len(batch) < _PAGE:
            break
    return result


async def preload_from_session(
    cache: CatalogCache, session: AsyncSession
) -> PreloadResult:
    """Preload từ 1 session Postgres — lifespan dùng hàm này (mở
    session 1 lần rồi đóng); test dùng ``cache.preload`` với fake
    repo thay cho hàm này."""
    from app.repositories.postgres import (
        PostgresCourseRepository,
        PostgresGrammarFoundationRepository,
        PostgresGrammarPointRepository,
        PostgresKanjiRepository,
        PostgresLessonRepository,
        PostgresWordCharacterRepository,
        PostgresWordOccurrenceRepository,
        PostgresWordRepository,
        PostgresWrittenCharacterRepository,
    )

    result = await cache.preload(
        courses=PostgresCourseRepository(session),
        lessons=PostgresLessonRepository(session),
        words=PostgresWordRepository(session),
        occurrences=PostgresWordOccurrenceRepository(session),
        word_characters=PostgresWordCharacterRepository(session),
        characters=PostgresWrittenCharacterRepository(session),
        grammar_points=PostgresGrammarPointRepository(session),
        foundations=PostgresGrammarFoundationRepository(session),
        kanji=PostgresKanjiRepository(session),
    )
    # Tách ORM khỏi session trước khi đóng — tránh
    # DetachedInstanceError khi bước 2 chạm thuộc tính chưa nạp
    # (mọi cột đã nạp lúc query nên vẫn đọc được sau khi tách).
    session.expunge_all()
    return result


async def run_preload_with_retries(
    cache: CatalogCache,
    session_factory: Callable[[], AsyncIterator[AsyncSession]],
    *,
    max_attempts: int = PRELOAD_MAX_ATTEMPTS,
    retry_delay: float = PRELOAD_RETRY_DELAY_SECONDS,
    sleep: Callable[[float], Any] = asyncio.sleep,
) -> None:
    """Preload có retry cho lifespan: tối đa ``max_attempts`` lần,
    cách nhau ``retry_delay`` giây; hết retry vẫn lỗi → cache
    "unavailable" (app chạy tiếp, endpoint đọc DB như cũ).

    ``session_factory`` là callable trả về async context manager
    session (vd ``AsyncSessionLocal``). CancelledError không bị nuốt
    (là BaseException, không phải Exception) — tắt app giữa chừng
    thì task dừng đúng.
    """
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            async with session_factory() as session:
                await preload_from_session(cache, session)
            _log.info(
                "catalog cache ready sau %d lan thu", attempt
            )
            return
        except Exception as exc:  # noqa: BLE001 — mọi lỗi DB đều retry
            last_error = exc
            _log.warning(
                "preload lan %d/%d that bai: %s",
                attempt,
                max_attempts,
                exc,
            )
            if attempt < max_attempts:
                await sleep(retry_delay)
    cache.mark_unavailable(str(last_error))
