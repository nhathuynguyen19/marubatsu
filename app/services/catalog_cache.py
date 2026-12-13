"""RAM cache dữ liệu chung — Kế hoạch cache server, bước 1 (khung +
preload) + bước 2 (đổi ruột endpoint đọc sang RAM).

Bước 2 (đây): các endpoint đọc Kho (`/sync/version`,
`/catalog/delta`, `/sync/delta`, `/catalog/full`, `/sync/full` phần
Kho) phục vụ từ RAM đã preload thay vì quét DB mỗi lần; phần user
của `/sync/full`/`/sync/delta` vẫn đọc DB như cũ. Service truyền
cache vào qua constructor (mặc định None → đường DB cũ, test cũ
không đổi); endpoint nào cache chưa ready thì chờ `wait_ready`
(tối đa 30s) rồi phục vụ từ RAM, hết timeout/lỗi thì fallback DB.

Version CHỈ CÓ MỘT NGUỒN DUY NHẤT: ``self.versions``
(``CatalogVersions``, 8 nhóm, timestamp-max — V11/V12 đã merge nên
kanji + foundations + written_characters đều có `edited_at` thật).
Bước 1 còn giữ ``extra_versions`` (hash SHA-256 cho
written_characters + EPOCH cho kanji/foundations) vì lúc đó V11/V12
chưa merge — bước 2 XÓA HẲN: không còn hash, không còn EPOCH
fallback, không còn 2 nguồn version lệch nhau.

Tái kiểm tra lười (§5.3C): ``get_versions`` kiểm tra lại DB khi đã
>60s từ lần kiểm tra gần nhất (tối đa 1 lần/60s, có lock chống chạy
trùng); lệch nhóm nào thì reload nhóm đó từ DB + log WARNING; DB lỗi
thì giữ snapshot RAM cũ (không 500).

Bước 3 (write-through, §5.4 + §5.5 + §5.3C): việc ghi qua app cập nhật
RAM ngay sau khi DB commit thành công (``apply_*`` — chỉ gọi SAU commit,
lấy dữ liệu từ response body); đánh dấu dirty khi lỗi (``mark_dirty``) —
lần tái kiểm tra tiếp theo reload nhóm dirty từ DB trước khi trả; tái
kiểm tra ngay sau ghi (``CatalogService.sync_cache_after_write``) để bắt
hiệu ứng phụ response không trả về; task nền 60s (``run_revalidation_loop``)
bắt thay đổi ngoài app (seed/SQL tay/migration). Tombstone xóa hẳn ở
module ``hard_delete_tombstones`` (bước Q3) — delta từ RAM đã cộng id xóa
hẳn; write-through xóa hẳn chỉ gỡ từ khỏi dict RAM (xem
``apply_word_hard_deleted``). Giới hạn: tombstone mất sau restart —
client lâu không mở trang vẫn cần đối chiếu count (lưới cuối, phía
frontend).

Thiết kế (kế hoạch §5.1/§5.2/§3.4):
- ``CatalogCache`` giữ toàn bộ dữ liệu chung trong RAM: dict theo nhóm +
  version từng nhóm + cờ ``ready`` + ``asyncio.Lock`` cho reload.
- CHỈ chứa dữ liệu chung CÔNG KHAI (``is_public=true`` theo Q2/V10) —
  dòng nháp không vào cache; dữ liệu user (custom words / progress /
  states) KHÔNG vào cache.
- Mỗi nhóm lưu cả 2 dạng: ORM (để tính delta — cần ``edited_at`` /
  ``is_deleted`` / ``is_public`` mà schema ``*Out`` không có) + bản
  Pydantic ``*Out`` đã serialize sẵn (``model_dump(mode="json")``).
  Bước 2 trả response từ dict ORM (đường serialize giống hệt đường DB
  cũ nên response giống hệt); bản ``*_json`` giữ lại cho tối ưu sau,
  chưa dùng ở bước 2. Kanji + foundations chưa có schema ``*Out``
  nên chỉ lưu ORM cho 2 nhóm này.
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
  đọc DB như hiện tại), log ERROR, ``/health`` trả thêm trường
  ``catalog_cache: "unavailable"``.
- Delta từ RAM (bước 2) chỉ có 5 nhóm cũ (courses/lessons/words/
  occurrences/grammar_points) — kanji/foundations/written_characters
  CHỈ CÓ VERSION, không có delta rows (xem ghi chú ở
  ``catalog_versions.compute_catalog_delta_from_cache``): client thấy
  version nhóm đó khác thì tải lại toàn bộ nhóm từ endpoint chuyên
  biệt (`/catalog/kanji`, `/catalog/characters`, `/kho/foundations`
  admin) thay vì merge delta.

Cache kết quả dựng Kanji (Chủ tịch duyệt 12/12): danh sách dict trả
cho ``GET /catalog/kanji`` (kanji + course/lesson suy ra từ
words/occurrences) được dựng 1 lần rồi giữ trong RAM, khóa theo
version (timestamp-max + count) của 5 nhóm liên quan
(kanji/words/occurrences/lessons/courses) cộng một "thế hệ" tăng
mỗi khi dữ liệu liên quan trong RAM bị thay (preload/reload nhóm
lệch/write-through từ + occurrence/mark_dirty nhóm liên quan) — thế
hệ bắt cả thay đổi trong app mà version không nhích (vd sửa
``written_form`` khi ``edited_at`` chưa vượt mốc MAX hiện tại).
Thay đổi ngoài app (seed/SQL tay) được bắt bởi tái kiểm tra lười
§5.3C: service gọi ``get_versions`` trước khi đọc cache kết quả,
nhóm lệch bị reload + thế hệ tăng nên kết quả cũ tự hết hiệu lực,
không trả dữ liệu cũ quá chu kỳ tái kiểm tra của RAM cache.
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Iterable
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
    GroupVersion,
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
# Tái kiểm tra lười (§5.3C): tối thiểu 60s giữa 2 lần kiểm tra DB.
REVALIDATE_INTERVAL_SECONDS = 60.0
# Tên 8 nhóm trong CatalogVersions (dùng khi so lệch lúc tái kiểm tra).
_GROUP_NAMES = (
    "courses",
    "lessons",
    "words",
    "occurrences",
    "grammar_points",
    "kanji",
    "foundations",
    "written_characters",
)
# Nhóm quyết định kết quả dựng Kanji: dòng kanji + course/lesson suy
# ra từ words (written_form) / occurrences (word -> lesson) /
# lessons (tên bài, course_id) / courses (mã/tên khóa). Nhóm khác
# (grammar/foundations/written_characters) đổi không làm kết quả
# Kanji cũ đi nên không nằm trong khóa.
_KANJI_ROW_GROUPS = (
    "kanji",
    "words",
    "occurrences",
    "lessons",
    "courses",
)


@dataclass(frozen=True)
class PreloadResult:
    """Kết quả một lần preload thành công — để log + test."""

    counts: dict[str, int]
    durations: dict[str, float]
    total_seconds: float


def _word_effective(word: Word) -> datetime:
    """Mốc thay đổi của 1 từ — nhóm words dùng
    MAX(COALESCE(edited_at, created_at)) (xem _version_stamp)."""
    return word.edited_at or word.created_at or EPOCH


def _row_effective(row: WordOccurrence | GrammarFoundation) -> datetime:
    """Mốc thay đổi của 1 dòng có edited_at (occurrences/foundations)
    — MAX(edited_at), không COALESCE (giống _version_stamp)."""
    return row.edited_at or EPOCH


def _bump_versions(
    versions: CatalogVersions, group: str, version: datetime, count: int
) -> CatalogVersions:
    """CatalogVersions mới với 1 nhóm đổi version/count — frozen nên
    phải thay bằng `replace`; `catalog_version` tính lại trong
    `__post_init__` (max 8 nhóm)."""
    return replace(
        versions, **{group: GroupVersion(version=version, count=count)}
    )


class CatalogCache:
    """Toàn bộ dữ liệu chung trong RAM (cấu trúc §5.1)."""

    def __init__(self) -> None:
        # -- Dữ liệu ORM (nguồn thật để tính delta ở bước 2) --------
        self.courses: dict[UUID, Course] = {}
        self.lessons: dict[UUID, Lesson] = {}
        self.words: dict[UUID, Word] = {}
        self.deleted_words: dict[UUID, Word] = {}
        self.deleted_word_ids: set[UUID] = set()
        self.occurrences: dict[UUID, WordOccurrence] = {}
        self.by_word: dict[UUID, list[UUID]] = {}
        self.grammar_points: dict[str, GrammarPoint] = {}
        self.deleted_grammar_points: dict[str, GrammarPoint] = {}
        self.deleted_grammar_ids: set[str] = set()
        self.written_characters: dict[UUID, WrittenCharacter] = {}
        # RAM nét bài: word_id -> [(vị trí, character_id)] để trả
        # nét bài hiện tại không query DB (Giám đốc duyệt 11/12).
        self.characters_by_word: dict[UUID, list[tuple[int, UUID]]] = {}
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
        # CHỈ CÓ MỘT NGUỒN: timestamp-max 8 nhóm (V11/V12 đã merge).
        # Bước 1 còn `extra_versions` (hash + EPOCH) — bước 2 XÓA HẲN.
        self.versions: CatalogVersions | None = None
        # Mốc lần tái kiểm tra DB gần nhất (§5.3C) — None = chưa kiểm
        # tra lần nào kể từ preload (lần gọi version đầu tiên sau
        # >60s sẽ kiểm tra).
        self.last_revalidated_at: datetime | None = None
        # -- Dirty (§5.4, bước 3): nhóm RAM có thể đã lệch DB sau khi
        # write-through lỗi — lần tái kiểm tra tiếp theo reload nhóm
        # đó từ DB trước khi trả, thay vì trả RAM cũ. Không bao giờ
        # tự "sửa" DB cho khớp RAM. Ghi chú: `mark_dirty` là hàm
        # đồng bộ (không await) nên set này an toàn trong asyncio
        # (code đồng bộ chạy nguyên tử giữa các lần await); các hàm
        # apply_* đổi set này khi đang giữ `self._lock`.
        self.dirty: set[str] = set()
        # -- Cache kết quả dựng Kanji (xem docstring module) ----------
        # `_kanji_rows` là danh sách dict đã dựng (chưa lọc số nét,
        # kèm stroke_data) ứng với `_kanji_rows_key`; `_kanji_generation`
        # tăng mỗi khi dữ liệu liên quan trong RAM thay đổi để khóa cũ
        # không bao giờ khớp lại, kể cả khi version không nhích.
        self._kanji_rows: list[dict] | None = None
        self._kanji_rows_key: tuple | None = None
        self._kanji_generation: int = 0
        # -- Trạng thái: "loading" | "ready" | "unavailable" ----------
        self.status: str = "loading"
        self._ready: asyncio.Event = asyncio.Event()
        self._lock: asyncio.Lock = asyncio.Lock()
        self._revalidate_lock: asyncio.Lock = asyncio.Lock()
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
        True khi ready trong timeout, False khi hết timeout HOẶC
        preload thất bại hẳn (không chờ hết timeout khi đã rõ là
        "unavailable" — bước 2 sửa so với bước 1, lúc đó
        `mark_unavailable` không đánh thức người chờ)."""
        if self.status == "unavailable":
            return False
        if self._ready.is_set():
            return self.status == "ready"
        try:
            await asyncio.wait_for(self._ready.wait(), timeout=timeout)
        except TimeoutError:
            return False
        return self.status == "ready"

    def mark_unavailable(self, reason: str) -> None:
        """Đánh dấu preload thất bại hẳn — app chạy chế độ "không
        cache" (§5.2); endpoint vẫn đọc DB như cũ. Đánh thức cả
        người đang chờ `wait_ready` (đặt `_ready`) để họ fallback DB
        ngay thay vì chờ hết timeout 30s."""
        self.status = "unavailable"
        self._ready.set()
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

    def lesson_characters(
        self, lesson_id: UUID
    ) -> list[WrittenCharacter] | None:
        """Nét của một bài từ RAM, None khi bài không trong cache.

        Từ của bài lấy qua occurrences, ký tự qua characters_by_word,
        khử trùng giữ thứ tự xuất hiện đầu tiên.
        """
        if lesson_id not in self.lessons:
            return None
        seen: set[UUID] = set()
        result: list[WrittenCharacter] = []
        for occ in self.occurrences.values():
            if occ.lesson_id != lesson_id:
                continue
            for _pos, char_id in sorted(
                self.characters_by_word.get(occ.word_id, [])
            ):
                if char_id in seen:
                    continue
                seen.add(char_id)
                char = self.written_characters.get(char_id)
                if char is not None:
                    result.append(char)
        return result

    # -- Cache kết quả dựng Kanji -------------------------------------
    # Service dựng danh sách dict 1 lần từ RAM rồi lưu ở đây; các
    # request sau dùng lại nguyên kết quả (chỉ lọc/cắt trang trên bản
    # sao) thay vì quét kanji + words/occurrences mỗi lần. Khóa gồm
    # thế hệ dữ liệu + version/count 5 nhóm liên quan: bất kỳ thay
    # đổi nào ở dữ liệu liên quan (trong app qua write-through, ngoài
    # app qua reload nhóm lệch lúc tái kiểm tra) đều làm khóa cũ
    # không khớp nữa nên kết quả cũ tự hết hiệu lực.

    def kanji_rows_key(self) -> tuple | None:
        """Khóa cache kết quả Kanji hiện tại — None khi cache chưa
        ready (caller đọc DB như cũ)."""
        if not self.available or self.versions is None:
            return None
        return (
            self._kanji_generation,
            *(getattr(self.versions, name) for name in _KANJI_ROW_GROUPS),
        )

    def get_kanji_rows(self, key: tuple) -> list[dict] | None:
        """Kết quả Kanji đã dựng cho đúng `key`, None khi chưa có /
        khóa đã cũ. Caller KHÔNG sửa list/dict trả về (copy khi lọc
        + cắt trang) để không làm bẩn bản cache."""
        if key is not None and key == self._kanji_rows_key:
            return self._kanji_rows
        return None

    def store_kanji_rows(self, key: tuple, rows: list[dict]) -> None:
        """Lưu kết quả vừa dựng — chỉ khi `key` vẫn là khóa hiện tại
        (dữ liệu không đổi trong lúc dựng); khóa đã cũ thì bỏ, lần
        đọc sau dựng lại từ dữ liệu mới."""
        if key == self.kanji_rows_key():
            self._kanji_rows = rows
            self._kanji_rows_key = key

    def _invalidate_kanji_rows(self) -> None:
        """Dữ liệu liên quan vừa thay trong RAM: tăng thế hệ + bỏ kết
        quả đã dựng. Gọi trong mọi đường thay dict liên quan
        (preload/reload/write-through/mark_dirty) — kể cả khi version
        nhóm không nhích."""
        self._kanji_generation += 1
        self._kanji_rows = None
        self._kanji_rows_key = None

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
        không vào cache. Từng nhóm tải qua loader riêng (``_load_*``)
        để tái kiểm tra (§5.3C) dùng lại khi reload nhóm lệch.
        """
        started = time.monotonic()
        durations: dict[str, float] = {}

        async def _timed(name: str, coro) -> Any:
            group_started = time.monotonic()
            result = await coro
            durations[name] = time.monotonic() - group_started
            return result

        # 1. Khóa — gốc, tải đầu.
        new_courses = await _timed("courses", _load_courses(courses))
        # 2. Bài — lessons.course_id → courses.
        new_lessons = await _timed("lessons", _load_lessons(lessons))
        # 3. Từ — chỉ dòng visible; dòng xóa mềm giữ lại CẢ DÒNG
        # (không chỉ id) để delta từ RAM kiểm được mốc thay đổi.
        visible_words, deleted_words = await _timed(
            "words", _load_words(words)
        )
        # 4. Occurrences (+ index phụ by_word).
        new_occurrences, new_by_word = await _timed(
            "occurrences", _load_occurrences(occurrences)
        )
        # 5. Ký tự viết — chỉ ký tự dùng ≥1 lần: có link
        # word_characters tới ≥1 từ công khai visible đã tải ở bước 3.
        # (Link tới từ đã xóa mềm / từ nháp không tính — cache chỉ
        # chứa dữ liệu chung công khai.)
        new_characters, new_characters_by_word = await _timed(
            "written_characters",
            _load_characters(word_characters, characters, visible_words),
        )
        # 6. Ngữ pháp — chỉ dòng visible; dòng xóa mềm giữ lại cả dòng.
        visible_grammar, deleted_grammar = await _timed(
            "grammar_points", _load_grammar(grammar_points)
        )
        # 7. Kiến thức nền — bảng riêng, hiện 0 dòng.
        new_foundations = await _timed(
            "foundations", _load_foundations(foundations)
        )
        # 8. Bảng kanji riêng — hiện 0 dòng (ký tự kanji là view lọc
        # trên written_characters, không tải riêng — xem §3.4).
        new_kanji = await _timed("kanji_table", _load_kanji(kanji))

        # Version 8 nhóm: COUNT + MAX tổng hợp từ DB (logic
        # cache-delta đã có — MAX tính cả dòng đã xóa mềm nên phải
        # query lại, không tính từ dict đã lọc). V11/V12 đã merge nên
        # kanji + foundations + written_characters đều có version thật
        # (timestamp-max) — ĐÂY LÀ NGUỒN VERSION DUY NHẤT, không còn
        # hash/EPOCH fallback như bước 1.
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
            self.deleted_words = deleted_words
            self.deleted_word_ids = set(deleted_words)
            self.occurrences = new_occurrences
            self.by_word = new_by_word
            self.grammar_points = visible_grammar
            self.deleted_grammar_points = deleted_grammar
            self.deleted_grammar_ids = set(deleted_grammar)
            self.written_characters = new_characters
            self.characters_by_word = new_characters_by_word
            self.foundations = new_foundations
            self.kanji_table = new_kanji
            self.courses_json = new_courses_json
            self.lessons_json = new_lessons_json
            self.words_json = new_words_json
            self.occurrences_json = new_occurrences_json
            self.grammar_points_json = new_grammar_json
            self.written_characters_json = new_characters_json
            self.versions = versions
            # Vừa tải xong từ DB nên versions đang mới — lần tái kiểm
            # tra đầu tiên là 60s sau (tránh tốn 8 aggregate ngay).
            self.last_revalidated_at = datetime.now(timezone.utc)
            # Preload nạp lại toàn bộ từ DB nên mọi nhóm dirty đều đã
            # sạch (bước 3).
            self.dirty.clear()
            # Dữ liệu vừa hoán đổi toàn bộ — kết quả Kanji đã dựng
            # từ snapshot cũ hết hiệu lực.
            self._invalidate_kanji_rows()
            self.preload_durations = dict(durations)
            self.preload_total_seconds = time.monotonic() - started
            self.status = "ready"
            self._ready.set()

        counts = {
            "courses": len(new_courses),
            "lessons": len(new_lessons),
            "words": len(visible_words),
            "deleted_word_ids": len(deleted_words),
            "occurrences": len(new_occurrences),
            "written_characters": len(new_characters),
            "grammar_points": len(visible_grammar),
            "deleted_grammar_ids": len(deleted_grammar),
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

    async def get_versions(
        self,
        *,
        courses: CourseRepository,
        lessons: LessonRepository,
        words: WordRepository,
        occurrences: WordOccurrenceRepository,
        grammar_points: GrammarPointRepository,
        kanji: KanjiRepository,
        foundations: GrammarFoundationRepository,
        written_characters: WrittenCharacterRepository,
        word_characters: WordCharacterRepository | None = None,
        now: datetime | None = None,
    ) -> CatalogVersions | None:
        """Version Kho từ RAM + tái kiểm tra lười (§5.3C, bước 2) —
        vỏ mỏng quanh `revalidate(force=False)`: <60s từ lần kiểm tra
        gần nhất và không có nhóm dirty thì trả snapshot RAM ngay
        (0 query DB). Cache chưa ready/unavailable → None (caller
        đọc DB)."""
        return await self.revalidate(
            courses=courses,
            lessons=lessons,
            words=words,
            occurrences=occurrences,
            grammar_points=grammar_points,
            kanji=kanji,
            foundations=foundations,
            written_characters=written_characters,
            word_characters=word_characters,
            now=now,
            force=False,
        )

    async def revalidate(
        self,
        *,
        courses: CourseRepository,
        lessons: LessonRepository,
        words: WordRepository,
        occurrences: WordOccurrenceRepository,
        grammar_points: GrammarPointRepository,
        kanji: KanjiRepository,
        foundations: GrammarFoundationRepository,
        written_characters: WrittenCharacterRepository,
        word_characters: WordCharacterRepository | None = None,
        now: datetime | None = None,
        force: bool = False,
    ) -> CatalogVersions | None:
        """Tái kiểm tra RAM cache với DB (§5.3C, bước 3) — HÀM CHUNG
        cho cả 3 đường: lazy (``get_versions``, force=False), task
        nền 60s và tái kiểm tra ngay sau ghi (force=True).

        - ``force=False``: chỉ chạy khi đã >60s từ lần kiểm tra gần
          nhất HOẶC có nhóm dirty; chưa tới lúc thì trả snapshot RAM
          ngay (0 query). ``force=True``: chạy ngay bất kể mốc.
        - Tính lại versions từ DB (8 aggregate); lệch nhóm nào thì
          reload nhóm đó từ DB + log WARNING; nhóm dirty luôn reload
          dù version có lệch hay không (dữ liệu RAM có thể lệch dù
          version trùng — vd write-through lỗi giữa chừng); reload
          xong thì hết dirty.
        - DB lỗi / reload lỗi thì giữ snapshot RAM cũ (không 500).
        - Lock chống 2 lần tái kiểm tra chạy trùng; caller vào sau
          kiểm tra lại mốc trong lock (có thể caller trước vừa xong).
        - Cache chưa ready/unavailable → None.
        """
        if not self.available or self.versions is None:
            return None
        check_at = now or datetime.now(timezone.utc)
        if not force and not self.dirty:
            last = self.last_revalidated_at
            if (
                last is not None
                and (check_at - last).total_seconds()
                < REVALIDATE_INTERVAL_SECONDS
            ):
                return self.versions
        async with self._revalidate_lock:
            if not force and not self.dirty:
                last = self.last_revalidated_at
                if (
                    last is not None
                    and (check_at - last).total_seconds()
                    < REVALIDATE_INTERVAL_SECONDS
                ):
                    return self.versions
            try:
                fresh = await compute_catalog_versions(
                    courses=courses,
                    lessons=lessons,
                    words=words,
                    occurrences=occurrences,
                    grammar_points=grammar_points,
                    kanji=kanji,
                    foundations=foundations,
                    written_characters=written_characters,
                    only_public=True,
                )
            except Exception as exc:  # noqa: BLE001 — DB lỗi thì giữ RAM cũ
                _log.warning(
                    "tai kiem tra version that bai (%s) — giu ban RAM cu",
                    exc,
                )
                return self.versions
            drifted = {
                name
                for name in _GROUP_NAMES
                if getattr(fresh, name) != getattr(self.versions, name)
            }
            if "words" in drifted:
                # Tập ký tự "dùng ≥1 lần" suy ra từ words — words đổi
                # thì tập dùng có thể đổi dù version nhóm characters
                # không nhích, nên reload luôn characters.
                drifted.add("written_characters")
            # Nhóm dirty luôn reload (xem docstring trên).
            drifted |= set(self.dirty)
            if not drifted:
                self.last_revalidated_at = check_at
                return self.versions
            _log.warning(
                "catalog cache lech DB o nhom %s — dang reload",
                sorted(drifted),
            )
            try:
                await self._reload_groups(
                    drifted,
                    courses=courses,
                    lessons=lessons,
                    words=words,
                    occurrences=occurrences,
                    word_characters=word_characters,
                    characters=written_characters,
                    grammar_points=grammar_points,
                    foundations=foundations,
                    kanji=kanji,
                    fresh_versions=fresh,
                    now=check_at,
                )
            except Exception as exc:  # noqa: BLE001 — reload lỗi thì giữ RAM cũ
                _log.warning(
                    "reload nhom lech that bai (%s) — giu ban RAM cu",
                    exc,
                )
                return self.versions
            self.dirty -= drifted
            return fresh

    def mark_dirty(self, group: str) -> None:
        """Đánh dấu 1 nhóm RAM có thể đã lệch DB (§5.4, bước 3) — lần
        tái kiểm tra tiếp theo reload nhóm đó từ DB trước khi trả.
        Gọi khi write-through nhóm đó lỗi (caller đã log ERROR).
        Không làm gì khi cache chưa ready (preload sau nạp lại)."""
        if not self.available:
            return
        self.dirty.add(group)
        if group in _KANJI_ROW_GROUPS:
            # RAM nhóm liên quan có thể đã lệch DB — không phục vụ
            # kết quả Kanji dựng từ snapshot cũ nữa.
            self._invalidate_kanji_rows()
        _log.warning(
            "catalog cache nhom %s bi danh dirty — se reload tu DB o "
            "lan tai kiem tra tiep theo",
            group,
        )

    # -- Write-through (§5.4, bước 3) ---------------------------------
    # Quy tắc chung: CHỈ gọi SAU KHI DB commit thành công (router gọi
    # sau khi service trả về — service dùng @atomic nên lúc trả về là
    # đã commit). Dữ liệu lấy từ response body (dòng vừa ghi), KHÔNG
    # query lại DB. Không làm gì khi cache chưa ready (preload sau sẽ
    # nạp từ DB). Mỗi hàm cập nhật dict + json + versions của nhóm
    # mình (version = max(cũ, mốc dòng mới) — chỉ tiến, không lùi;
    # count = số dòng visible trong RAM). Chỉ dòng CÔNG KHAI mới vào
    # cache / ảnh hưởng version (Q2: only_public) — dòng nháp thì gỡ
    # khỏi dict, không nhích version.
    async def apply_word(self, word: Word) -> None:
        """Write-through 1 từ Kho: sửa / khôi phục / xóa mềm (§5.4).
        - Visible công khai → upsert vào `words` (+ json), gỡ khỏi
          `deleted_words`.
        - Xóa mềm công khai → chuyển sang `deleted_words` (+ id vào
          `deleted_word_ids` để delta trả).
        - Nháp → gỡ khỏi cả 2 dict (không vào cache).
        - Version words = max(cũ, edited_at/created_at của từ),
          count = số từ visible trong RAM."""
        if not self.available or self.versions is None:
            return
        async with self._lock:
            # written_form đổi có thể đổi course/lesson của kanji —
            # kết quả Kanji đã dựng hết hiệu lực kể cả khi version
            # words không nhích.
            self._invalidate_kanji_rows()
            was_visible = word.id in self.words
            was_deleted = word.id in self.deleted_words
            self.words.pop(word.id, None)
            self.words_json.pop(word.id, None)
            self.deleted_words.pop(word.id, None)
            self.deleted_word_ids.discard(word.id)
            public_visible = (
                word.is_public is not False and not word.is_deleted
            )
            public_deleted = (
                word.is_public is not False and bool(word.is_deleted)
            )
            if public_visible:
                self.words[word.id] = word
                self.words_json[word.id] = WordOut.model_validate(
                    word
                ).model_dump(mode="json")
            elif public_deleted:
                self.deleted_words[word.id] = word
                self.deleted_word_ids.add(word.id)
            elif not was_visible and not was_deleted:
                # Dòng nháp chưa từng trong cache — không ảnh hưởng
                # gì tới RAM công khai, không nhích version.
                return
            self.versions = _bump_versions(
                self.versions,
                "words",
                max(self.versions.words.version, _word_effective(word)),
                len(self.words),
            )
            # Business xóa mềm (13/12): occurrence của từ đã xóa/nháp
            # loại khỏi RAM/counts/delta (DB vẫn giữ để khôi phục);
            # khôi phục thì occurrence không còn trong RAM nên đánh
            # dirty để tái kiểm tra ngay sau ghi reload từ DB.
            if not public_visible:
                occ_ids = self.by_word.pop(word.id, [])
                for occ_id in occ_ids:
                    self.occurrences.pop(occ_id, None)
                    self.occurrences_json.pop(occ_id, None)
                if occ_ids or was_visible:
                    self.versions = _bump_versions(
                        self.versions,
                        "occurrences",
                        max(
                            self.versions.occurrences.version,
                            _word_effective(word),
                        ),
                        len(self.occurrences),
                    )
                    self.dirty.add("written_characters")
            elif was_deleted:
                self.dirty.add("occurrences")
                self.dirty.add("written_characters")

    async def apply_word_hard_deleted(self, word_id: UUID) -> None:
        """Write-through xóa hẳn 1 từ (§5.5): gỡ từ khỏi `words` /
        `deleted_words` (+ json), gỡ mọi occurrence của nó khỏi dict
        + index phụ, xóa links khỏi index ký tự (đọc từ by_word —
        links word_characters là DB cascade, không nằm trong cache).
        - Version words: MAX giữ nguyên (không biết MAX mới nếu
          không query — tái kiểm tra ngay sau ghi sẽ sửa); count =
          số từ visible còn lại.
        - Tập ký tự "dùng ≥1 lần" có thể đổi (từ này là người dùng
          duy nhất của 1 ký tự) → đánh dirty written_characters để
          tái kiểm tra ngay sau ghi reload lại.
        - Tombstone id xóa hẳn KHÔNG ghi ở đây — service đã ghi vào
          module `hard_delete_tombstones` lúc xóa DB (bước Q3);
          delta từ RAM cộng id đó (xem compute_catalog_delta_from_cache)."""
        if not self.available or self.versions is None:
            return
        async with self._lock:
            self._invalidate_kanji_rows()
            self.words.pop(word_id, None)
            self.words_json.pop(word_id, None)
            self.deleted_words.pop(word_id, None)
            self.deleted_word_ids.discard(word_id)
            occ_ids = self.by_word.pop(word_id, [])
            for occ_id in occ_ids:
                self.occurrences.pop(occ_id, None)
                self.occurrences_json.pop(occ_id, None)
            self.dirty.add("written_characters")
            self.versions = _bump_versions(
                self.versions,
                "words",
                self.versions.words.version,
                len(self.words),
            )
            if occ_ids:
                self.versions = _bump_versions(
                    self.versions,
                    "occurrences",
                    self.versions.occurrences.version,
                    len(self.occurrences),
                )

    async def apply_occurrence(self, occ: WordOccurrence) -> None:
        """Write-through 1 occurrence (§5.4): nối link / chuyển
        custom → link / Đ18 tạo occurrence. Visible công khai →
        upsert vào `occurrences` (+ json) + index phụ `by_word`;
        nháp → gỡ khỏi dict + index. Version occurrences =
        max(cũ, edited_at của occurrence), count = số occurrence
        visible trong RAM."""
        if not self.available or self.versions is None:
            return
        async with self._lock:
            # Link word -> lesson đổi có thể đổi course/lesson của
            # kanji trong từ đó.
            self._invalidate_kanji_rows()
            was_present = occ.id in self.occurrences
            self.occurrences.pop(occ.id, None)
            self.occurrences_json.pop(occ.id, None)
            ids = self.by_word.get(occ.word_id)
            if ids is not None and occ.id in ids:
                ids.remove(occ.id)
                if not ids:
                    del self.by_word[occ.word_id]
            public_visible = occ.is_public is not False
            # Occurrence KHÔNG có cột is_deleted (xóa vật lý, không
            # xóa mềm) nên chỉ cần is_public.
            if public_visible:
                self.occurrences[occ.id] = occ
                self.occurrences_json[occ.id] = (
                    WordOccurrenceOut.model_validate(occ).model_dump(
                        mode="json"
                    )
                )
                self.by_word.setdefault(occ.word_id, []).append(occ.id)
                self.by_word[occ.word_id].sort()
            elif not was_present:
                return
            self.versions = _bump_versions(
                self.versions,
                "occurrences",
                max(
                    self.versions.occurrences.version,
                    _row_effective(occ),
                ),
                len(self.occurrences),
            )

    async def apply_occurrence_deleted(self, occ_id: UUID) -> None:
        """Write-through gỡ 1 occurrence (§5.4 — remove-origin):
        xóa khỏi dict + json + index phụ. Version occurrences: MAX
        giữ nguyên (tái kiểm tra ngay sau ghi sửa nếu cần); count =
        số occurrence còn lại."""
        if not self.available or self.versions is None:
            return
        async with self._lock:
            self._invalidate_kanji_rows()
            occ = self.occurrences.pop(occ_id, None)
            self.occurrences_json.pop(occ_id, None)
            if occ is not None:
                ids = self.by_word.get(occ.word_id)
                if ids is not None and occ_id in ids:
                    ids.remove(occ_id)
                    if not ids:
                        del self.by_word[occ.word_id]
            self.versions = _bump_versions(
                self.versions,
                "occurrences",
                self.versions.occurrences.version,
                len(self.occurrences),
            )

    async def apply_foundation(self, row: GrammarFoundation) -> None:
        """Write-through 1 kiến thức nền (§5.4): tạo/sửa → upsert
        vào `foundations`; xóa mềm → gỡ khỏi dict. Version
        foundations = max(cũ, edited_at của dòng), count = số dòng
        trong RAM. Tiền đề: service đã đóng dấu `edited_at=now` lúc
        tạo/sửa/xóa (bước 3) — không thì version nhóm này không nhích."""
        if not self.available or self.versions is None:
            return
        async with self._lock:
            was_present = row.id in self.foundations
            self.foundations.pop(row.id, None)
            public_visible = (
                row.is_public is not False and not row.is_deleted
            )
            if public_visible:
                self.foundations[row.id] = row
            elif not was_present:
                return
            self.versions = _bump_versions(
                self.versions,
                "foundations",
                max(
                    self.versions.foundations.version,
                    _row_effective(row),
                ),
                len(self.foundations),
            )

    async def _reload_groups(
        self,
        drifted: set[str],
        *,
        courses: CourseRepository,
        lessons: LessonRepository,
        words: WordRepository,
        occurrences: WordOccurrenceRepository,
        word_characters: WordCharacterRepository | None,
        characters: WrittenCharacterRepository,
        grammar_points: GrammarPointRepository,
        foundations: GrammarFoundationRepository,
        kanji: KanjiRepository,
        fresh_versions: CatalogVersions,
        now: datetime,
    ) -> None:
        """Reload nhóm lệch từ DB rồi hoán đổi nguyên tử cùng versions
        mới (dưới 1 lock). Tải theo thứ tự §3.4 (characters phụ thuộc
        words). Lỗi ở bất kỳ nhóm nào thì raise — caller giữ nguyên
        cache cũ (không hoán đổi nửa vời).

        `word_characters=None` (service không có repo link) thì bỏ qua
        reload written_characters — dict ký tự có thể lệch tập dùng
        tới lần preload sau, nhưng không endpoint bước 2 nào đọc dict
        này (chỉ `versions` mới là nguồn cho endpoint); log rõ.
        """
        new_courses = new_lessons = None
        new_words = new_deleted_words = None
        new_occurrences = new_by_word = None
        new_characters = None
        new_characters_by_word: dict = {}
        new_grammar = new_deleted_grammar = None
        new_foundations = None
        new_kanji = None
        if "courses" in drifted:
            new_courses = await _load_courses(courses)
        if "lessons" in drifted:
            new_lessons = await _load_lessons(lessons)
        if "words" in drifted:
            new_words, new_deleted_words = await _load_words(words)
        if "occurrences" in drifted:
            new_occurrences, new_by_word = await _load_occurrences(
                occurrences
            )
        if "written_characters" in drifted:
            if word_characters is None:
                _log.warning(
                    "bo qua reload written_characters (thieu repo "
                    "word_characters) — dict ky tu co the lech tap dung "
                    "toi lan preload sau; versions van moi"
                )
            else:
                words_for_used = (
                    new_words if new_words is not None else self.words
                )
                (
                    new_characters,
                    new_characters_by_word,
                ) = await _load_characters(
                    word_characters, characters, words_for_used
                )
        if "grammar_points" in drifted:
            new_grammar, new_deleted_grammar = await _load_grammar(
                grammar_points
            )
        if "foundations" in drifted:
            new_foundations = await _load_foundations(foundations)
        if "kanji" in drifted:
            new_kanji = await _load_kanji(kanji)

        async with self._lock:
            if new_courses is not None:
                self.courses = new_courses
                self.courses_json = _to_json(new_courses, CourseOut)
            if new_lessons is not None:
                self.lessons = new_lessons
                self.lessons_json = _to_json(new_lessons, LessonOut)
            if new_words is not None:
                assert new_deleted_words is not None
                self.words = new_words
                self.deleted_words = new_deleted_words
                self.deleted_word_ids = set(new_deleted_words)
                self.words_json = _to_json(new_words, WordOut)
            if new_occurrences is not None:
                assert new_by_word is not None
                self.occurrences = new_occurrences
                self.by_word = new_by_word
                self.occurrences_json = _to_json(
                    new_occurrences, WordOccurrenceOut
                )
            if new_characters is not None:
                self.written_characters = new_characters
                self.characters_by_word = new_characters_by_word
                self.written_characters_json = _to_json(
                    new_characters, WrittenCharacterOut
                )
            if new_grammar is not None:
                assert new_deleted_grammar is not None
                self.grammar_points = new_grammar
                self.deleted_grammar_points = new_deleted_grammar
                self.deleted_grammar_ids = set(new_deleted_grammar)
                self.grammar_points_json = _to_json(
                    new_grammar, GrammarPointOut
                )
            if new_foundations is not None:
                self.foundations = new_foundations
            if new_kanji is not None:
                self.kanji_table = new_kanji
            if drifted.intersection(_KANJI_ROW_GROUPS):
                # Nhóm liên quan vừa reload từ DB (thay đổi ngoài
                # app) — kết quả Kanji cũ hết hiệu lực.
                self._invalidate_kanji_rows()
            self.versions = fresh_versions
            self.last_revalidated_at = now


async def _load_courses(
    courses: CourseRepository,
) -> dict[UUID, Course]:
    """1. Khóa — gốc, tải đầu (§3.4)."""
    return {
        row.id: row
        for row in await _page_all(courses.list, only_public=True)
    }


async def _load_lessons(
    lessons: LessonRepository,
) -> dict[UUID, Lesson]:
    """2. Bài — lessons.course_id → courses."""
    return {
        row.id: row
        for row in await _page_all(lessons.list, only_public=True)
    }


async def _load_words(
    words: WordRepository,
) -> tuple[dict[UUID, Word], dict[UUID, Word]]:
    """3. Từ — (dòng visible, dòng xóa mềm). Dòng xóa mềm giữ lại CẢ
    DÒNG (không chỉ id) để delta từ RAM kiểm được mốc thay đổi
    (`_word_changed` cần created_at/edited_at)."""
    visible: dict[UUID, Word] = {}
    deleted: dict[UUID, Word] = {}
    for row in await _page_all(
        words.list, include_deleted=True, only_public=True
    ):
        if row.is_deleted:
            deleted[row.id] = row
        else:
            visible[row.id] = row
    return visible, deleted


async def _load_occurrences(
    occurrences: WordOccurrenceRepository,
) -> tuple[dict[UUID, WordOccurrence], dict[UUID, list[UUID]]]:
    """4. Occurrences (+ index phụ by_word để lọc theo từ)."""
    rows = {
        row.id: row
        for row in await _page_all(occurrences.list, only_public=True)
    }
    by_word: dict[UUID, list[UUID]] = {}
    for occ in rows.values():
        by_word.setdefault(occ.word_id, []).append(occ.id)
    for occ_ids in by_word.values():
        occ_ids.sort()
    return rows, by_word


async def _load_characters(
    word_characters: WordCharacterRepository,
    characters: WrittenCharacterRepository,
    visible_words: dict[UUID, Word],
) -> tuple[dict[UUID, WrittenCharacter], dict[UUID, list]]:
    """5. Ký tự viết — chỉ ký tự dùng ≥1 lần: có link
    word_characters tới ≥1 từ công khai visible. (Link tới từ đã xóa
    mềm / từ nháp không tính.) Kèm index nét theo từ cho RAM bài."""
    used_character_ids: set[UUID] = set()
    by_word: dict[UUID, list[tuple[int, UUID]]] = {}
    for link in await _page_all(word_characters.list):
        if link.word_id in visible_words:
            used_character_ids.add(link.character_id)
            by_word.setdefault(link.word_id, []).append(
                (link.position_in_word, link.character_id)
            )
    chars = {
        row.id: row
        for row in await _page_all(characters.list, only_public=True)
        if row.id in used_character_ids
    }
    return chars, by_word


async def _load_grammar(
    grammar_points: GrammarPointRepository,
) -> tuple[dict[str, GrammarPoint], dict[str, GrammarPoint]]:
    """6. Ngữ pháp — (dòng visible, dòng xóa mềm giữ cả dòng)."""
    visible: dict[str, GrammarPoint] = {}
    deleted: dict[str, GrammarPoint] = {}
    for row in await _page_all(
        grammar_points.list, include_deleted=True, only_public=True
    ):
        if row.is_deleted:
            deleted[row.id] = row
        else:
            visible[row.id] = row
    return visible, deleted


async def _load_foundations(
    foundations: GrammarFoundationRepository,
) -> dict[UUID, GrammarFoundation]:
    """7. Kiến thức nền — bảng riêng."""
    return {
        row.id: row
        for row in await _page_all(foundations.list, only_public=True)
    }


async def _load_kanji(kanji: KanjiRepository) -> dict[UUID, Kanji]:
    """8. Bảng kanji riêng (ký tự kanji là view lọc trên
    written_characters, không tải riêng — xem §3.4)."""
    return {
        row.id: row
        for row in await _page_all(kanji.list, only_public=True)
    }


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


async def revalidate_from_session(
    cache: CatalogCache, session: AsyncSession, *, force: bool = True
) -> CatalogVersions | None:
    """Tái kiểm tra cache từ 1 session Postgres (§5.3C, bước 3) —
    task nền 60s + hook sau ghi dùng qua hàm này (mở session 1 lần
    rồi đóng); test dùng ``cache.revalidate`` với fake repo thay cho
    hàm này. Trả versions RAM mới (sau reload nếu lệch) hoặc None
    khi cache chưa ready. Tách ORM khỏi session như preload (mọi cột
    đã nạp lúc query nên vẫn đọc được sau khi tách)."""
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

    result = await cache.revalidate(
        courses=PostgresCourseRepository(session),
        lessons=PostgresLessonRepository(session),
        words=PostgresWordRepository(session),
        occurrences=PostgresWordOccurrenceRepository(session),
        grammar_points=PostgresGrammarPointRepository(session),
        kanji=PostgresKanjiRepository(session),
        foundations=PostgresGrammarFoundationRepository(session),
        written_characters=PostgresWrittenCharacterRepository(session),
        word_characters=PostgresWordCharacterRepository(session),
        force=force,
    )
    session.expunge_all()
    return result


async def run_revalidation_loop(
    cache: CatalogCache,
    session_factory: Callable[[], AsyncIterator[AsyncSession]],
    *,
    interval: float = REVALIDATE_INTERVAL_SECONDS,
    sleep: Callable[[float], Any] = asyncio.sleep,
) -> None:
    """Task nền tái kiểm tra 60s (§5.3C, bước 3): mỗi ``interval``
    giây mở session, tính lại versions từ DB, reload nhóm lệch.

    - Ngủ TRƯỚC lần kiểm tra đầu tiên (preload vừa xong đã đặt mốc
      — lần kiểm tra đầu là 60s sau startup; app test sống ngắn không
      bao giờ chạm tới lần đầu).
    - DB lỗi thì log WARNING rồi thử lại chu kỳ sau — lỗi DB không
      giết task nền. CancelledError không bị nuốt (là BaseException)
      — tắt app giữa chừng thì task dừng đúng.
    """
    while True:
        await sleep(interval)
        try:
            async with session_factory() as session:
                await revalidate_from_session(cache, session, force=True)
        except Exception as exc:  # noqa: BLE001 — lỗi DB không giết task
            _log.warning(
                "tai kiem tra dinh ky that bai (%s) — thu lai sau %ss",
                exc,
                interval,
            )
