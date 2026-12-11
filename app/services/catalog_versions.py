"""Version + delta của Kho dùng chung cho cache-delta (anh duyệt 10/12 15:48).

CHỈ CÓ MỘT CHỖ tính version / delta Kho — cả SyncService (đã đăng
nhập) và CatalogService (công khai) đều gọi vào đây, không nhân đôi
logic, để 2 đường không lệch nhau. Bước 2 thêm bản RAM
(`compute_catalog_delta_from_cache`) bên cạnh bản DB
(`compute_catalog_delta`) — 2 bản DÙNG CHUNG luật lọc (hàm
`_changed_by_edited_at` / `_word_changed` / tombstone) nên trả giống
hệt nhau trên cùng dữ liệu; test RAM-vs-DB bắt buộc phải khớp (trừ
`now`). Khi đổi luật lọc thì sửa cả 2 bản + chạy test so sánh.

Version dùng timestamp-max, không dùng hash nội dung:
- Mỗi nhóm Kho trả {version, count}: version = timestamp thay đổi
  mới nhất của nhóm, count = số dòng visible (không xóa mềm).
  MAX tính trên MỌI dòng kể cả đã xóa mềm — xóa mềm là một thay
  đổi đã đóng dấu `edited_at` nên version phải nhích để client
  kiểm version thấy đổi mà gọi delta lấy `deleted_word_ids` /
  `deleted_grammar_point_ids`; chỉ COUNT là dòng visible.
- words: MAX(COALESCE(edited_at, created_at)) — từ mới chèn chưa
  có edited_at thì lấy created_at.
- Các nhóm khác: MAX(edited_at), hoặc epoch 1970-01-01T00:00:00Z
  khi chưa có timestamp nào.
- catalog_version = max của 8 version nhóm.
- Tính bằng COUNT + MAX tổng hợp ở repository (version_stats),
  không fetch hết dòng cho endpoint version.

`last_sync` LUÔN là `catalog_version` từ response full/delta gần
nhất — KHÔNG BAO GIỜ dùng `now` làm mốc: now sinh lúc tạo response,
có thể sau lúc đọc dữ liệu; thay đổi commit trong khoảng đó có
timestamp sớm hơn now nhưng không nằm trong snapshot nên since=now
sẽ sót. Full endpoint chỉ thêm `versions`, không thêm `now`; `now`
trong /sync/version và /sync/delta chỉ để tham khảo. Client dùng mốc
server đưa, không dùng đồng hồ của nó.

Lọc delta:
- courses / lessons / grammar_points: dòng có edited_at >= since,
  HOẶC edited_at NULL thì vẫn đưa vào (không chứng minh được là nó
  chưa đổi — an toàn hơn bỏ sót; sau migration V5 backfill thì mọi
  dòng đều có edited_at).
- words: đổi khi created_at / edited_at >= since; từ xóa mềm mà đổi
  sau mốc thì vào deleted_word_ids (luật cũ của SyncService); từ xóa
  hẳn mà đổi sau mốc thì vào deleted_word_ids nhờ tombstone RAM (Q3,
  anh duyệt 11/12 — xem `hard_delete_tombstones`; tombstone mất sau
  restart, client lâu không đồng bộ vẫn cần đối chiếu `count`).
- occurrences: trả ĐỦ danh sách chỉ khi nhóm occurrences đổi từ
  since (version >= since) HOẶC có từ nào trong delta — vì xóa vật
  lý occurrence không để lại tombstone, client chỉ biết occurrences
  đã đổi nhờ từ chủ bị bump edited_at (xem WordService).
- courses / lessons hiện không có API sửa, chỉ seed — version của
  chúng chỉ đổi khi seed lại / migration, trừ khi API sửa sau này
  đóng dấu edited_at (giới hạn đã biết, ghi chú ở model).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING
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

from .hard_delete_tombstones import hard_deleted_since

if TYPE_CHECKING:
    from app.repositories.protocols import (
        CourseRepository,
        GrammarFoundationRepository,
        GrammarPointRepository,
        KanjiRepository,
        LessonRepository,
        WordOccurrenceRepository,
        WordRepository,
        WrittenCharacterRepository,
    )

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)

_PAGE = 500


@dataclass(frozen=True)
class GroupVersion:
    """Version + số lượng của một nhóm Kho."""

    version: datetime
    count: int


@dataclass(frozen=True)
class CatalogVersions:
    """Version của toàn bộ Kho: 8 nhóm + mốc chung cho client."""

    courses: GroupVersion
    lessons: GroupVersion
    words: GroupVersion
    occurrences: GroupVersion
    grammar_points: GroupVersion
    kanji: GroupVersion
    foundations: GroupVersion
    written_characters: GroupVersion
    catalog_version: datetime = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "catalog_version",
            max(
                group.version
                for group in (
                    self.courses,
                    self.lessons,
                    self.words,
                    self.occurrences,
                    self.grammar_points,
                    self.kanji,
                    self.foundations,
                    self.written_characters,
                )
            ),
        )


@dataclass
class CatalogDelta:
    """Phần thay đổi của Kho kể từ `since` — dùng chung cho
    GET /sync/delta (kèm thêm dữ liệu user ở SyncService) và
    GET /catalog/delta (chỉ Kho, công khai)."""

    since: datetime
    now: datetime
    courses: list[Course] = field(default_factory=list)
    lessons: list[Lesson] = field(default_factory=list)
    words: list[Word] = field(default_factory=list)
    deleted_word_ids: list[UUID] = field(default_factory=list)
    grammar_points: list[GrammarPoint] = field(default_factory=list)
    deleted_grammar_point_ids: list[str] = field(default_factory=list)
    occurrences: list[WordOccurrence] = field(default_factory=list)
    versions: CatalogVersions | None = None


def _changed_by_edited_at(
    edited_at: datetime | None, since: datetime
) -> bool:
    """Dòng đổi từ mốc không: edited_at >= since, hoặc NULL thì coi
    như đổi (không chứng minh được là chưa đổi)."""
    return edited_at is None or edited_at >= since


def _word_changed(word: Word, since: datetime) -> bool:
    if word.created_at is not None and word.created_at >= since:
        return True
    return (
        word.edited_at is not None and word.edited_at >= since
    )


async def compute_catalog_versions(
    *,
    courses: "CourseRepository",
    lessons: "LessonRepository",
    words: "WordRepository",
    occurrences: "WordOccurrenceRepository",
    grammar_points: "GrammarPointRepository",
    kanji: "KanjiRepository",
    foundations: "GrammarFoundationRepository",
    written_characters: "WrittenCharacterRepository",
    only_public: bool = False,
) -> CatalogVersions:
    """Version 8 nhóm Kho bằng COUNT + MAX tổng hợp (không fetch hết
    dòng). Mỗi version_stats trả (timestamp mới nhất hoặc None,
    số dòng visible); None → epoch. Nhóm rỗng (kể cả kanji /
    foundations / written_characters khi chưa có dòng nào) trả (None,
    0) → version = EPOCH (quy ước nhóm rỗng hiện có).

    Q2 cache server (V10): ``only_public=True`` thì MAX + COUNT chỉ
    tính trên dòng công khai — sửa dòng nháp không làm version nhích,
    COUNT khớp số dòng trong /catalog/full.

    Q8 cache server (V11): thêm 2 nhóm kanji + foundations bằng
    timestamp-max (MAX(edited_at)) như các nhóm khác; `edited_at`
    của 2 bảng này có từ migration V11 (backfill bằng thời điểm
    migration cho dòng hiện có).

    V12 cache server (khuyến nghị (ii), anh chọn 11/12 07:07): thêm
    nhóm written_characters bằng timestamp-max (MAX(edited_at)) như
    các nhóm khác; `edited_at` của bảng này có từ migration V12
    (backfill bằng thời điểm migration cho dòng hiện có)."""
    async def _group(repo) -> GroupVersion:
        latest, count = await repo.version_stats(only_public=only_public)
        return GroupVersion(
            version=latest if latest is not None else EPOCH,
            count=count,
        )

    return CatalogVersions(
        courses=await _group(courses),
        lessons=await _group(lessons),
        words=await _group(words),
        occurrences=await _group(occurrences),
        grammar_points=await _group(grammar_points),
        kanji=await _group(kanji),
        foundations=await _group(foundations),
        written_characters=await _group(written_characters),
    )


async def compute_catalog_delta(
    *,
    courses: "CourseRepository",
    lessons: "LessonRepository",
    words: "WordRepository",
    occurrences: "WordOccurrenceRepository",
    grammar_points: "GrammarPointRepository",
    kanji: "KanjiRepository",
    foundations: "GrammarFoundationRepository",
    written_characters: "WrittenCharacterRepository",
    since: datetime,
    now: datetime,
    only_public: bool = False,
) -> CatalogDelta:
    """Phần thay đổi của Kho kể từ `since` (xem ghi chú đầu file).

    Q2 cache server (V10): ``only_public=True`` thì delta chỉ chứa
    dòng công khai — dòng nháp không xuất hiện trong delta.

    V11 (Q8): version của delta đã gồm kanji + foundations (qua
    compute_catalog_versions); hàng delta (delta rows) vẫn chỉ có
    5 nhóm — delta rows cho kanji/foundations là follow-up (cùng
    bước 2 RAM delta), chưa có trong batch này. **Bước 2 quyết:
    GIỮ 5 nhóm, không thêm delta rows cho 3 nhóm mới** (xem
    `compute_catalog_delta_from_cache`): 3 nhóm này chỉ có version,
    client thấy version nhóm đó khác thì tải lại toàn bộ nhóm từ
    endpoint chuyên biệt (`/catalog/kanji`, `/catalog/characters`,
    `/kho/foundations` admin) thay vì merge delta — đúng mẫu client
    đã dùng cho 3 nhóm này từ trước (chúng chưa bao giờ có delta
    rows; thêm field mới vào DeltaOut/CatalogDeltaOut sẽ đổi hợp
    đồng response trong khi chưa có client nào tiêu thụ).

    V12 (khuyến nghị (ii)): version của delta đã gồm thêm
    written_characters (qua compute_catalog_versions); hàng delta
    vẫn chỉ có 5 nhóm — delta rows cho written_characters là
    follow-up (cùng bước 2 RAM delta), chưa có trong batch này —
    **bước 2 quyết như trên: giữ 5 nhóm** (ký tự viết client đã lưu
    theo ký tự `catalog:characters:<ch>` kèm version, version khác
    thì tải lại ký tự đó — xem kế hoạch module-cache)."""
    versions = await compute_catalog_versions(
        courses=courses,
        lessons=lessons,
        words=words,
        occurrences=occurrences,
        grammar_points=grammar_points,
        kanji=kanji,
        foundations=foundations,
        written_characters=written_characters,
        only_public=only_public,
    )

    delta_courses = [
        row
        for row in await _page(
            lambda o, l: courses.list(
                offset=o, limit=l, only_public=only_public
            )
        )
        if _changed_by_edited_at(row.edited_at, since)
    ]
    delta_lessons = [
        row
        for row in await _page(
            lambda o, l: lessons.list(
                offset=o, limit=l, only_public=only_public
            )
        )
        if _changed_by_edited_at(row.edited_at, since)
    ]

    delta_words: list[Word] = []
    deleted_word_ids: list[UUID] = []
    for word in await _page(
        lambda o, l: words.list(
            offset=o,
            limit=l,
            include_deleted=True,
            only_public=only_public,
        )
    ):
        if word.is_deleted:
            if _word_changed(word, since):
                deleted_word_ids.append(word.id)
        elif _word_changed(word, since):
            delta_words.append(word)

    delta_grammar: list[GrammarPoint] = []
    deleted_grammar_ids: list[str] = []
    for row in await _page(
        lambda o, l: grammar_points.list(
            offset=o,
            limit=l,
            include_deleted=True,
            only_public=only_public,
        )
    ):
        if row.is_deleted:
            if _changed_by_edited_at(row.edited_at, since):
                deleted_grammar_ids.append(row.id)
        elif _changed_by_edited_at(row.edited_at, since):
            delta_grammar.append(row)

    # Q3 (anh duyệt 11/12): từ Kho bị XÓA HẲN không còn dòng trong DB
    # nên vòng lặp trên không thấy — lấy thêm từ tombstone RAM (xem
    # `hard_delete_tombstones`): id xóa từ mốc trở đi thì vào
    # `deleted_word_ids` như xóa mềm. Đặt TRƯỚC khi tính
    # `include_occurrences` để client nhận đủ occurrences khi có từ
    # bị xóa hẳn (như khi có từ trong delta).
    deleted_word_ids.extend(hard_deleted_since(since))

    # Occurrences chỉ trả đủ khi nhóm occurrences đổi từ since, hoặc
    # có từ nào trong delta (từ chủ bị bump edited_at khi occurrence
    # của nó bị xóa vật lý — không có tombstone để bắt riêng).
    include_occurrences = (
        versions.occurrences.version >= since
        or bool(delta_words)
        or bool(deleted_word_ids)
    )
    delta_occurrences = (
        await _page(
            lambda o, l: occurrences.list(
                offset=o, limit=l, only_public=only_public
            )
        )
        if include_occurrences
        else []
    )

    return CatalogDelta(
        since=since,
        now=now,
        courses=delta_courses,
        lessons=delta_lessons,
        words=delta_words,
        deleted_word_ids=deleted_word_ids,
        grammar_points=delta_grammar,
        deleted_grammar_point_ids=deleted_grammar_ids,
        occurrences=delta_occurrences,
        versions=versions,
    )


def compute_catalog_delta_from_cache(
    cache,
    *,
    since: datetime,
    now: datetime,
) -> CatalogDelta:
    """Phần thay đổi của Kho kể từ `since` — tính TRONG RAM (bước 2),
    không quét DB.

    CÙNG LUẬT LỌC với `compute_catalog_delta` (DB) nên 2 đường trả
    giống hệt nhau trên cùng dữ liệu (test RAM-vs-DB bắt buộc phải
    khớp, trừ `now`): courses/lessons lọc `edited_at >= since`
    (NULL thì tính là đổi); words lọc `created_at`/`edited_at`
    (xóa mềm đổi từ mốc thì vào `deleted_word_ids`); grammar tương
    tự; occurrences trả đủ khi nhóm occurrences đổi từ mốc HOẶC có
    từ trong delta; từ xóa hẳn lấy từ tombstone RAM
    (`hard_deleted_since`, cùng hàm như đường DB).

    Delta rows CHỈ CÓ 5 nhóm cũ — kanji/foundations/written_characters
    chỉ có version trong `versions` (quyết bước 2, xem ghi chú V11/V12
    ở `compute_catalog_delta`): client thấy version nhóm đó khác thì
    tải lại toàn bộ nhóm từ endpoint chuyên biệt (`/catalog/kanji`,
    `/catalog/characters`, `/kho/foundations` admin). `cache` phải
    ready (`versions` không None) — caller (service) đảm bảo trước
    khi gọi (chờ `wait_ready` + tái kiểm tra lười qua `get_versions`).

    Lưu ý tập ký tự dùng: cache chỉ giữ ký tự dùng ≥1 lần bởi từ công
    khai visible — ký tự chưa từng dùng (vd ぬ/ヌ/ヲ) không nằm trong
    cache và cũng không có delta rows (nhóm này vốn không có delta
    rows); chúng gần như bất biến (chỉ đổi khi seed lại).
    """
    versions = cache.versions
    assert versions is not None, "cache chua ready — goi sau wait_ready"

    delta_courses = [
        row
        for row in cache.courses.values()
        if _changed_by_edited_at(row.edited_at, since)
    ]
    delta_lessons = [
        row
        for row in cache.lessons.values()
        if _changed_by_edited_at(row.edited_at, since)
    ]

    delta_words: list[Word] = []
    deleted_word_ids: list[UUID] = []
    for word in cache.words.values():
        if _word_changed(word, since):
            delta_words.append(word)
    for word in cache.deleted_words.values():
        if _word_changed(word, since):
            deleted_word_ids.append(word.id)

    delta_grammar: list[GrammarPoint] = []
    deleted_grammar_ids: list[str] = []
    for row in cache.grammar_points.values():
        if _changed_by_edited_at(row.edited_at, since):
            delta_grammar.append(row)
    for row in cache.deleted_grammar_points.values():
        if _changed_by_edited_at(row.edited_at, since):
            deleted_grammar_ids.append(row.id)

    # Từ xóa hẳn: như đường DB — lấy thêm từ tombstone RAM, đặt
    # TRƯỚC khi tính `include_occurrences` (như compute_catalog_delta).
    deleted_word_ids.extend(hard_deleted_since(since))

    include_occurrences = (
        versions.occurrences.version >= since
        or bool(delta_words)
        or bool(deleted_word_ids)
    )
    delta_occurrences = (
        list(cache.occurrences.values()) if include_occurrences else []
    )

    return CatalogDelta(
        since=since,
        now=now,
        courses=delta_courses,
        lessons=delta_lessons,
        words=delta_words,
        deleted_word_ids=deleted_word_ids,
        grammar_points=delta_grammar,
        deleted_grammar_point_ids=deleted_grammar_ids,
        occurrences=delta_occurrences,
        versions=versions,
    )


async def _page(fetch) -> list:
    # Quét toàn bộ theo trang 500 — giống SyncService._page.
    # Perf (11/12): dừng khi batch nhỏ hơn cỡ trang — xem
    # CatalogService._page (cùng logic, cùng lý do).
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
