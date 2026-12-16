"""SyncService — đọc đồng bộ (delta + toàn bộ) + đẩy tiến độ theo lô
— Marubatsu (Phần 3 §1.1).

Ràng buộc §1.1: trình duyệt giữ bản sao local đầy đủ, mở trang đọc
local trước; đồng bộ nền chỉ lấy/gửi PHẦN THAY ĐỔI kể từ lần đồng bộ
trước (dựa vào `edited_at` / `updated_at` / `last_marked_at`).
Service này chỉ ĐỌC để trả delta — không tính FSRS, không xây deck.

Đẩy tiến độ (`push`, POST /sync/push — anh dặn 12:35, 10/12):
chấm từ thì client chỉ lưu cache, bấm Sync (hoặc reload khi đã đăng
nhập) thì đẩy toàn bộ tiến độ + trạng thái trong cache lên server
theo lô để gộp. Luật gộp: upsert từng mục, giữ bản mới hơn theo
`last_marked_at` (tiến độ) / `updated_at` (trạng thái); đẩy lại cùng
dữ liệu 2 lần không nhân đôi dòng; reset (xóa) không nằm ở đây.
Trả lại toàn bộ FullCatalog đã gộp để client thay cache 1 lần.

Chế độ gộp lúc đăng nhập (`mode="merge"`, Q4 — anh duyệt đủ 3/3,
11/12 06:11, bản luật §6.4.1 trong ke-hoach-cache-server.md): chỉ
dùng cho lần đồng bộ lúc đăng nhập qua modal (khi user chọn đồng bộ
máy → DB). Tiến độ gộp THEO TỪNG TRƯỜNG thay vì newer-wins toàn
dòng: `mastery_level`/`difficulty`/`stability` lấy bản mới nhất,
`last_marked_at` lấy MAX, `reps` lấy MAX (ngoại lệ: `mastery_level`
mới nhất là `forgotten` thì `reps` lấy theo bên mới nhất = 0),
`ever_known` OR, đồng bộ TẤT CẢ các dòng progress (không lọc).
Trạng thái vẫn newer-wins như cũ ở cả 2 mode. Mặc định
`mode="newer_wins"` giữ nguyên hành vi /sync/push hiện tại.

Ghi chú về mốc thời gian:
- `courses` / `lessons` / `grammar_points` / `word_occurrences` có
  `edited_at` từ V5 (cache-delta, anh duyệt 10/12 15:48) nên delta
  lọc theo `edited_at >= since` thay vì trả toàn bộ; dòng chưa có
  edited_at (NULL) thì vẫn đưa vào (không chứng minh được là chưa
  đổi). Trước V5, courses/lessons không có cột thời gian nên delta
  luôn trả toàn bộ — luật cũ đã bỏ.
- `words` / `custom_words`: đổi khi `created_at` / `edited_at` >= mốc.
  Service xóa mềm / khôi phục luôn đóng dấu `edited_at = lúc xóa`
  (xem WordService) để delta bắt được; nếu không, từ bị xóa mềm mà
  `edited_at` cũ sẽ lọt khỏi delta.
- `occurrences`: trả đủ danh sách chỉ khi nhóm occurrences đổi từ
  mốc HOẶC có từ nào trong delta — xóa vật lý occurrence không để
  lại tombstone, client biết nhờ từ chủ bị bump edited_at (xem
  `app.services.catalog_versions`).
- `learning_progress`: đổi khi `last_marked_at` >= mốc. Reset tiến độ
  = xóa vật lý dòng nên delta KHÔNG phát hiện được dòng đã mất —
  trình duyệt phải lấy lại toàn bộ tiến độ khi đăng nhập (hoặc Phần 5
  thêm mốc đồng bộ cho reset — để mở, xem báo cáo Service).
- `user_study_state`: đổi khi `updated_at` >= mốc.
- `last_sync` LUÔN là `catalog_version` từ response full/delta gần
  nhất, KHÔNG BAO GIỜ dùng `now` làm mốc (xem catalog_versions).
"""

from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Protocol
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Course,
    CustomWord,
    GradeHistory,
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
    GrammarFoundationRepository,
    GrammarPointRepository,
    KanjiRepository,
    GradeHistoryRepository,
    LearningProgressRepository,
    LessonRepository,
    UserStudyStateRepository,
    WordCharacterRepository,
    WordOccurrenceRepository,
    WordRepository,
    WrittenCharacterRepository,
)
from app.constants import (
    MAX_CUSTOM_WORDS_PER_USER,
    MAX_STUDY_STATE_SCOPES_PER_USER,
)

from .catalog_cache import CatalogCache
from .catalog_versions import (
    CatalogVersions,
    compute_catalog_delta,
    compute_catalog_delta_from_cache,
    compute_catalog_versions,
)
from .common import (
    ServiceBase,
    atomic,
    clamp_client_fsrs,
    fsrs_due_at,
    grade_transition,
    has_format_chars,
    is_grade_before_due,
    strip_format_chars,
)
from .audit import add_audit_in_tx
from .errors import ValidationError
from .ranking import clean_client_event_id
from .study_state import clean_scope_key

_log = logging.getLogger("marubatsu.sync")

_PAGE = 500
# Giới hạn chống lạm dụng: 1 lần đẩy tối đa 10.000 mục (tiến độ +
# trạng thái). Kho chỉ có 2395 từ nên cache thật không bao giờ chạm
# ngưỡng này; vượt thì 422.
MAX_PUSH_ITEMS = 10000
_MASTERY_LEVELS = ("known", "half", "unknown", "forgotten")
_WRITE_MODES = (None, "guide", "free")
# Chế độ gộp tiến độ của POST /sync/push (Q4, §6.4.1): "newer_wins"
# là luật cũ (mặc định, giữ nguyên hành vi); "merge" là luật gộp
# theo từng trường, chỉ dùng cho lần đồng bộ lúc đăng nhập qua modal.
_PUSH_MODES = ("newer_wins", "merge")
# Lệch giờ client tối đa được tin khi làm mốc gộp (progress/state):
# mốc tương lai xa hơn server + 5 phút bị kẹp về trần này, tránh
# đồng hồ máy lệch thắng newer-wins vĩnh viễn.
_CLIENT_CLOCK_SKEW = timedelta(minutes=5)
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _clamp_client_stamp(stamp: datetime) -> datetime:
    ceiling = datetime.now(timezone.utc) + _CLIENT_CLOCK_SKEW
    return ceiling if stamp > ceiling else stamp


@dataclass
class Delta:
    """Phần thay đổi kể từ `since` — trình duyệt áp lên bản local."""

    since: datetime
    now: datetime
    courses: list[Course] = field(default_factory=list)
    lessons: list[Lesson] = field(default_factory=list)
    words: list[Word] = field(default_factory=list)
    deleted_word_ids: list[UUID] = field(default_factory=list)
    grammar_points: list[GrammarPoint] = field(default_factory=list)
    deleted_grammar_point_ids: list[str] = field(default_factory=list)
    occurrences: list[WordOccurrence] = field(default_factory=list)
    custom_words: list[CustomWord] = field(default_factory=list)
    deleted_custom_word_ids: list[UUID] = field(default_factory=list)
    progress: list[LearningProgress] = field(default_factory=list)
    study_states: list[UserStudyState] = field(default_factory=list)
    # Version 8 nhóm Kho (cache-delta): client lấy `catalog_version`
    # làm `last_sync` cho lần delta sau — KHÔNG dùng `now`.
    versions: CatalogVersions | None = None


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
    # Version 8 nhóm Kho (cache-delta) — xem ghi chú ở Delta.
    versions: CatalogVersions | None = None


@dataclass
class PushSlim:
    """Response gọn của POST /sync/push?slim=1 (chốt 13/12): chỉ
    phần đã gộp/thay đổi — KHÔNG kèm catalog Kho (~0,5 MB gzip mỗi
    lần sync như response FullCatalog cũ). Client sync thường chỉ
    dùng progress + study_states để gộp vào cache sẵn có."""

    progress: list[LearningProgress] = field(default_factory=list)
    study_states: list[UserStudyState] = field(default_factory=list)
    custom_words: list[CustomWord] = field(default_factory=list)
    deleted_custom_word_ids: list[UUID] = field(default_factory=list)
    versions: CatalogVersions | None = None
    server_now: datetime | None = None
    # Tong dong progress server cua user (16/12): client doi chieu
    # cache local thieu muc cu thi pull epoch heal, watermark pull
    # chi lay phan moi nen khong tu chua cache bi cat.
    progress_total: int | None = None


@dataclass
class ProgressPushItem:
    """1 dòng tiến độ client đẩy lên — đúng trường LearningProgress."""

    word_id: UUID | None = None
    custom_word_id: UUID | None = None
    mastery_level: str = "unknown"
    last_marked_at: datetime | None = None
    reps: int = 0
    difficulty: float | None = None
    stability: float | None = None
    ever_known: bool = False
    grade: str | None = None
    client_event_id: str | None = None
    # Mốc chấm thật khi last_marked_at bị giữ nguyên (Thuộc lặp
    # trước hạn): lịch sử ghi graded_at, lịch ôn giữ mốc cũ.
    graded_at: datetime | None = None
    source: str | None = None


@dataclass
class RollbackPushItem:
    """Huy lan cham moi nhat qua sync (item rieng, khong fail batch)."""

    word_id: UUID | None = None
    custom_word_id: UUID | None = None
    expected_client_event_id: str | None = None
    rollback_event_id: str = ""


@dataclass
class CustomWordPushItem:
    client_id: UUID
    lesson_id: UUID
    written_form: str = ""
    reading: str = ""
    meaning: str | None = None


@dataclass
class StatePushItem:
    """1 trạng thái học client đẩy lên — đúng trường UserStudyState."""

    scope_key: str = ""
    current_word_id: UUID | None = None
    current_course_id: UUID | None = None
    current_lesson_id: UUID | None = None
    grammar_course_id: UUID | None = None
    grammar_lesson_id: UUID | None = None
    sidebar_is_collapsed: bool | None = None
    guide_seen: bool | None = None
    selected_lesson_ids: list | None = None
    checkpoint: dict | None = None
    write_mode: str | None = None
    sound_on: bool | None = None
    sound_volume: float | None = None
    updated_at: datetime | None = None


class SyncService(Protocol):
    """Đọc đồng bộ: delta theo mốc + toàn bộ lần đầu + đẩy theo lô."""

    async def get_versions(self) -> CatalogVersions:
        """Version 8 nhóm Kho (COUNT + MAX tổng hợp) — GET
        /sync/version dùng để kiểm tra nhẹ trước khi lấy delta."""
        ...

    async def get_delta(self, *, user_id: UUID, since: datetime) -> Delta:
        """Phần thay đổi của user kể từ `since` (mốc phải có múi giờ)."""
        ...

    async def get_full_catalog(self, *, user_id: UUID) -> FullCatalog:
        """Toàn bộ Kho đang hiển thị + dữ liệu cá nhân của user."""
        ...

    async def push(
        self,
        *,
        user_id: UUID,
        progress: list[ProgressPushItem],
        states: list[StatePushItem],
        mode: str = "newer_wins",
        custom_words: list[CustomWordPushItem] | None = None,
        rollbacks: list[RollbackPushItem] | None = None,
        slim: bool = False,
        pull_since: datetime | None = None,
    ) -> FullCatalog | PushSlim:
        """Gộp tiến độ + trạng thái từ cache client lên server rồi trả
        toàn bộ FullCatalog đã gộp, hoặc PushSlim (chỉ phần đã gộp,
        không catalog) khi `slim=True`. `mode="newer_wins"` (mặc định):
        luật mới-hơn-thắng toàn dòng; `mode="merge"` (Q4, §6.4.1):
        tiến độ gộp theo từng trường, chỉ dùng cho lần đồng bộ lúc
        đăng nhập qua modal — trạng thái vẫn newer-wins ở cả 2 mode."""
        ...


class DefaultSyncService(ServiceBase):
    """Bản cài đặt duy nhất — đọc qua repository protocols, đẩy thì
    ghi qua cùng session (ServiceBase + @atomic)."""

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
        custom_words: CustomWordRepository,
        progress: LearningProgressRepository,
        study_states: UserStudyStateRepository,
        word_characters: WordCharacterRepository | None = None,
        cache: CatalogCache | None = None,
        ranking=None,
        grade_history: GradeHistoryRepository | None = None,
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
        self._custom_words = custom_words
        self._progress = progress
        self._study_states = study_states
        # Bước 2: repo link từ-ký tự chỉ để cache tái kiểm tra lười
        # reload nhóm written_characters khi words lệch (None thì bỏ
        # qua reload nhóm đó — xem catalog_cache._reload_groups);
        # cache=None = chưa có RAM cache, đọc DB như cũ.
        self._word_characters = word_characters
        self._cache = cache
        # Hàng đợi chấm local: điểm ranking tính lúc sync từ sự kiện
        # grade có client_event_id (dedupe), cùng transaction push.
        self._ranking = ranking
        self._grade_history = grade_history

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

    async def get_versions(self) -> CatalogVersions:
        # Q2 cache server (V10): version/count phần Kho chỉ tính trên
        # dòng công khai — sửa dòng nháp không làm version nhích.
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

    async def get_delta(self, *, user_id: UUID, since: datetime) -> Delta:
        if since.tzinfo is None:
            raise ValidationError("mốc đồng bộ `since` phải có múi giờ")
        from datetime import timezone

        now = datetime.now(timezone.utc)
        # Phần Kho tính chung với GET /catalog/delta (không nhân đôi).
        # Bước 2: Kho từ RAM khi cache sẵn (get_versions đã chờ
        # preload + tái kiểm tra lười); phần user LUÔN đọc DB.
        kho = None
        if self._cache is not None:
            await self.get_versions()
            if self._cache.available:
                kho = compute_catalog_delta_from_cache(
                    self._cache, since=since, now=now
                )
        if kho is None:
            kho = await compute_catalog_delta(
            courses=self._courses,
            lessons=self._lessons,
            words=self._words,
            occurrences=self._occurrences,
            grammar_points=self._grammar_points,
            kanji=self._kanji,
            foundations=self._foundations,
            written_characters=self._characters,
            since=since,
            now=now,
            only_public=True,
        )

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
            if (getattr(row, "updated_at", None) or row.last_marked_at)
            >= since
        ]
        study_states = [
            row
            for row in await self._all_study_states(user_id)
            if row.updated_at is not None and row.updated_at >= since
        ]
        return Delta(
            since=since,
            now=now,
            courses=kho.courses,
            lessons=kho.lessons,
            words=kho.words,
            deleted_word_ids=kho.deleted_word_ids,
            grammar_points=kho.grammar_points,
            deleted_grammar_point_ids=kho.deleted_grammar_point_ids,
            occurrences=kho.occurrences,
            custom_words=custom_words,
            deleted_custom_word_ids=deleted_custom_word_ids,
            progress=progress,
            study_states=study_states,
            versions=kho.versions,
        )

    async def get_full_catalog(self, *, user_id: UUID) -> FullCatalog:
        versions = await self.get_versions()
        if self._cache is not None and self._cache.available:
            # Bước 2: phần Kho từ RAM — dict giữ thứ tự chèn lúc
            # preload (= thứ tự quét DB) nên thứ tự dòng như đường DB;
            # phần user (custom/progress/states) LUÔN đọc DB.
            cache = self._cache
            return FullCatalog(
                courses=list(cache.courses.values()),
                lessons=list(cache.lessons.values()),
                words=list(cache.words.values()),
                occurrences=list(cache.occurrences.values()),
                grammar_points=list(cache.grammar_points.values()),
                custom_words=await self._all_custom_words(user_id),
                progress=await self._all_progress(user_id),
                study_states=await self._all_study_states(user_id),
                versions=versions,
            )
        return FullCatalog(
            courses=await self._all_courses(),
            lessons=await self._all_lessons(),
            words=await self._all_words(),
            occurrences=await self._all_occurrences(),
            grammar_points=await self._all_grammar_points(),
            custom_words=await self._all_custom_words(user_id),
            progress=await self._all_progress(user_id),
            study_states=await self._all_study_states(user_id),
            versions=versions,
        )

    # -- Đẩy tiến độ theo lô (POST /sync/push) -------------------------

    async def push(
        self,
        *,
        user_id: UUID,
        progress: list[ProgressPushItem],
        states: list[StatePushItem],
        mode: str = "newer_wins",
        custom_words: list[CustomWordPushItem] | None = None,
        rollbacks: list[RollbackPushItem] | None = None,
        slim: bool = False,
        pull_since: datetime | None = None,
    ) -> FullCatalog | PushSlim:
        # Đua ghi đồng thời (chấm POST grade / push khác chèn cùng
        # dòng progress/state/custom giữa lúc push đọc bản cũ và
        # flush) làm unique violation -> 500 cả lô (log live 13/12
        # 21:35: uq_learning_progress_user_word). Transaction đã
        # rollback bởi @atomic; thử lại nguyên lô: lần sau đọc thấy
        # dòng vừa chèn và gộp newer-wins/merge như thường, không
        # nhân đôi. Tối đa 3 lần, lỗi khác vẫn nổi lên ngay.
        last_exc: IntegrityError | None = None
        for _attempt in range(3):
            try:
                return await self._push_once(
                    user_id=user_id,
                    progress=progress,
                    states=states,
                    mode=mode,
                    custom_words=custom_words,
                    rollbacks=rollbacks,
                    slim=slim,
                    pull_since=pull_since,
                )
            except IntegrityError as exc:
                last_exc = exc
        assert last_exc is not None
        raise last_exc

    @atomic
    async def _push_once(
        self,
        *,
        user_id: UUID,
        progress: list[ProgressPushItem],
        states: list[StatePushItem],
        mode: str = "newer_wins",
        custom_words: list[CustomWordPushItem] | None = None,
        rollbacks: list[RollbackPushItem] | None = None,
        slim: bool = False,
        pull_since: datetime | None = None,
    ) -> FullCatalog | PushSlim:
        if mode not in _PUSH_MODES:
            raise ValidationError(
                "mode phải là newer_wins hoặc merge, "
                f"nhận {mode!r}"
            )
        if len(progress) + len(states) > MAX_PUSH_ITEMS:
            raise ValidationError(
                "một lần đẩy tối đa "
                f"{MAX_PUSH_ITEMS} mục, nhận "
                f"{len(progress) + len(states)} mục"
            )
        for item in progress:
            self._validate_progress_item(item)
        for item in states:
            self._validate_state_item(item)
        if pull_since is not None:
            if pull_since.tzinfo is None:
                raise ValidationError(
                    "pull_since phải có múi giờ (vd ...Z)"
                )
            if pull_since > (
                datetime.now(timezone.utc) + _CLIENT_CLOCK_SKEW
            ):
                # Watermark hợp lệ lấy từ server_now của response
                # trước nên không thể vượt giờ server + lệch nhỏ;
                # tương lai xa là watermark nhiễm độc (đồng hồ máy
                # lệch) — pull lại từ epoch để heal toàn bộ một lần
                # thay vì trả rỗng và bỏ sót thay đổi máy khác.
                pull_since = _EPOCH
        # Từ bổ sung local của khách: tạo hoặc khớp cặp đã có,
        # ánh xạ client_id sang id server cho tiến độ kèm theo.
        id_map: dict[UUID, UUID] = {}
        # Bai da xoa HAN (cache may cu): custom moi tro lesson_id do
        # thi FK NOT NULL violation lam hong ca lo atomic (poison
        # pill nhu state #791). Bai con ke ca xoa mem/tat thi FK
        # thoa, giu nguyen; cap da co san khong tao dong moi nen
        # khong cham FK, van anh xa binh thuong o duoi.
        lesson_ids = list(dict.fromkeys(
            item.lesson_id for item in custom_words or []
            if item.lesson_id
        ))
        alive_lesson_ids = {
            row.id
            for row in await self._lessons.get_many_by_ids(
                lesson_ids, include_deleted=True, include_inactive=True
            )
        } if lesson_ids else set()
        if custom_words:
            # Race né trần custom qua sync: khóa tạo theo user
            # (cùng khóa đường tạo trực tiếp) trước khi tra cặp +
            # đếm trần cả lô.
            await self._custom_words.lock_create(user_id)
        for item in custom_words or []:
            # Chuan hoa NFC nhu duong tao/sua tu tu tao (words.py):
            # cap NFD (ka + dakuten ket hop) va NFC la cung mot cap,
            # khong chuan hoa thi thanh hai dong custom trung nhau.
            written = unicodedata.normalize(
                "NFC", item.written_form.strip()
            )
            reading = unicodedata.normalize(
                "NFC", item.reading.strip()
            )
            # Cap chua ky tu dinh dang vo hinh/bidi (Cf) bi chan o
            # duong tao truc tiep (words.py); sync thi bo qua item
            # nay nhu cap trong/ghost-lesson de khong tao dong
            # trung vo hinh va khong hong ca lo, progress tro
            # client_id cua no bi bo nhu custom khong ton tai.
            if (
                not written or not reading
                or has_format_chars(written)
                or has_format_chars(reading)
            ):
                continue
            existing = await self._custom_words.get_by_user_pair(
                user_id, written, reading, include_deleted=True
            )
            if existing is None:
                # Audit đợt 4: quota custom/user không vòng qua
                # sync — vượt trần thì bỏ item này như ghost-lesson
                # (không hỏng cả lô, progress trỏ client_id bị bỏ).
                rows = await self._custom_words.list_by_user(
                    user_id,
                    limit=MAX_CUSTOM_WORDS_PER_USER,
                    include_deleted=True,
                )
                if len(rows) >= MAX_CUSTOM_WORDS_PER_USER:
                    continue
            if existing is None and item.lesson_id not in alive_lesson_ids:
                # Khong null duoc lesson_id (NOT NULL), khong bia
                # bai: bo custom nay, progress tro client_id cua no
                # bi bo nhu custom khong ton tai, lo con lai van ghi.
                continue
            if existing is None:
                existing = CustomWord(
                    user_id=user_id,
                    lesson_id=item.lesson_id,
                    written_form=written,
                    reading=reading,
                    # Nghia NFC nhu duong tao/sua tu tu tao; Cf
                    # (zero-width/BOM/bidi) bi loai thay vi chan ca
                    # item de giu anh xa tien do, toan Cf -> None.
                    meaning=unicodedata.normalize(
                        "NFC",
                        strip_format_chars(item.meaning or "").strip(),
                    ) or None,
                )
                await self._custom_words.add(existing)
            id_map[item.client_id] = existing.id
        for item in progress:
            if item.custom_word_id in id_map:
                item.custom_word_id = id_map[item.custom_word_id]
        await self._push_progress_batch(user_id, progress, mode)
        for rb in rollbacks or []:
            if rb.custom_word_id in id_map:
                rb.custom_word_id = id_map[rb.custom_word_id]
            await self._push_rollback(user_id, rb)
        if rollbacks:
            # Slim doc lai dich rollback (ke ca da ve chua cham:
            # khong co dong = client xoa cache dich do).
            progress = progress + [
                ProgressPushItem(word_id=rb.word_id,
                                 custom_word_id=rb.custom_word_id,
                                 last_marked_at=_EPOCH)
                for rb in rollbacks
            ]
        for item in states:
            await self._push_state_guarded(user_id, item)
        if slim:
            return await self._push_slim_result(
                user_id, progress, states, id_map, pull_since
            )
        # Trả toàn bộ đã gộp để client thay cache 1 lần (đọc trong
        # cùng transaction nên thấy cả dòng vừa gộp).
        return await self.get_full_catalog(user_id=user_id)

    async def _push_slim_result(
        self,
        user_id: UUID,
        progress: list[ProgressPushItem],
        states: list[StatePushItem],
        id_map: dict[UUID, UUID],
        pull_since: datetime | None = None,
    ) -> PushSlim:
        """Chỉ đọc lại đúng phần vừa đẩy (đọc trong cùng transaction
        nên thấy cả dòng vừa gộp): progress theo đích đã đẩy,
        study_states theo scope đã đẩy, custom_words đã ánh xạ,
        versions Kho. Không đọc/serialize catalog."""
        word_ids = list(
            dict.fromkeys(i.word_id for i in progress if i.word_id)
        )
        custom_ids = list(
            dict.fromkeys(
                i.custom_word_id for i in progress if i.custom_word_id
            )
        )
        rows: list[LearningProgress] = []
        if word_ids or custom_ids:
            rows = await self._progress.list_by_user_targets(
                user_id,
                word_ids=word_ids,
                custom_word_ids=custom_ids,
            )
        scopes = {i.scope_key for i in states}
        study_states = [
            row
            for row in await self._all_study_states(user_id)
            if row.scope_key in scopes
        ] if scopes else []
        custom_words: list[CustomWord] = []
        if id_map:
            by_id = {
                row.id: row
                for row in await self._custom_words.get_many_by_ids(
                    list(id_map.values())
                )
            }
            custom_words = [
                by_id[cid] for cid in id_map.values() if cid in by_id
            ]
        deleted_custom_word_ids: list[UUID] = []
        progress_total: int | None = None
        if pull_since is not None:
            # Pull phan may khac thay doi tu watermark: progress theo
            # updated_at server (V39, fallback last_marked_at dong cu),
            # state theo updated_at, custom theo created/edited +
            # tombstone xoa. Hop voi phan vua push o tren, khong trung.
            seen_p = {row.id for row in rows}
            all_progress = await self._all_progress(user_id)
            progress_total = len(all_progress)
            for row in all_progress:
                stamp = getattr(row, "updated_at", None) \
                    or row.last_marked_at
                if stamp >= pull_since and row.id not in seen_p:
                    rows.append(row)
                    seen_p.add(row.id)
            seen_s = {row.scope_key for row in study_states}
            for row in await self._all_study_states(user_id):
                if (
                    row.scope_key not in seen_s
                    and row.updated_at is not None
                    and row.updated_at >= pull_since
                ):
                    study_states.append(row)
                    seen_s.add(row.scope_key)
            seen_c = {row.id for row in custom_words}
            for row in await self._all_custom_words(user_id):
                if not self._changed(row, pull_since):
                    continue
                if row.is_deleted:
                    deleted_custom_word_ids.append(row.id)
                elif row.id not in seen_c:
                    custom_words.append(row)
                    seen_c.add(row.id)
        return PushSlim(
            progress=rows,
            study_states=study_states,
            custom_words=custom_words,
            deleted_custom_word_ids=deleted_custom_word_ids,
            versions=await self.get_versions(),
            server_now=datetime.now(timezone.utc),
            progress_total=progress_total,
        )

    @staticmethod
    def _validate_progress_item(item: ProgressPushItem) -> None:
        targets = [
            t for t in (item.word_id, item.custom_word_id) if t is not None
        ]
        if len(targets) != 1:
            raise ValidationError(
                "mỗi dòng tiến độ phải có đúng một trong hai: "
                "word_id hoặc custom_word_id"
            )
        if item.mastery_level not in _MASTERY_LEVELS:
            raise ValidationError(
                "mastery_level phải là known, half, unknown hoặc "
                f"forgotten, nhận {item.mastery_level!r}"
            )
        if item.last_marked_at is None:
            raise ValidationError(
                "mỗi dòng tiến độ phải có last_marked_at (mốc gộp)"
            )
        if item.last_marked_at.tzinfo is None:
            raise ValidationError(
                "last_marked_at phải có múi giờ (vd ...Z)"
            )
        # Kẹp giờ client lệch tương lai tối đa server + 5 phút,
        # tránh mốc tương lai xa thắng mọi đồng bộ sau đó.
        item.last_marked_at = _clamp_client_stamp(item.last_marked_at)
        if item.graded_at is not None:
            if item.graded_at.tzinfo is None:
                raise ValidationError("graded_at phải có múi giờ")
            item.graded_at = _clamp_client_stamp(item.graded_at)
        if item.reps < 0:
            raise ValidationError(
                f"reps không được âm, nhận {item.reps}"
            )
        if item.difficulty is not None and not 0.0 <= item.difficulty <= 10.0:
            raise ValidationError(
                "difficulty phải trong [0, 10], "
                f"nhận {item.difficulty}"
            )
        if item.stability is not None and item.stability < 0:
            raise ValidationError(
                f"stability không được âm, nhận {item.stability}"
            )

    @staticmethod
    def _validate_state_item(item: StatePushItem) -> None:
        # " study " va "study" la hai dong PK khac nhau neu ghi
        # nguyen van; chuan hoa nhu save_state, toan khoang trang
        # bi chan thay vi thanh dong rac.
        item.scope_key = clean_scope_key(item.scope_key)
        if len(item.scope_key) > 100:
            raise ValidationError(
                "scope_key tối đa 100 ký tự, "
                f"nhận {len(item.scope_key)} ký tự"
            )
        if item.updated_at is None:
            raise ValidationError(
                "mỗi trạng thái phải có updated_at (mốc gộp)"
            )
        if item.updated_at.tzinfo is None:
            raise ValidationError("updated_at phải có múi giờ (vd ...Z)")
        # Cùng luật kẹp như last_marked_at: state updated_at tương
        # lai xa thắng newer-wins vĩnh viễn, máy khác không bao giờ
        # đồng bộ được vị trí học/checkpoint nữa.
        item.updated_at = _clamp_client_stamp(item.updated_at)
        if item.write_mode not in _WRITE_MODES:
            raise ValidationError(
                "write_mode phải là guide hoặc free, "
                f"nhận {item.write_mode!r}"
            )
        if (
            item.sound_volume is not None
            and not 0.0 <= item.sound_volume <= 1.0
        ):
            raise ValidationError(
                f"sound_volume phải trong [0, 1], nhận {item.sound_volume}"
            )
        if item.checkpoint is not None and not isinstance(
            item.checkpoint, dict
        ):
            raise ValidationError("checkpoint phải là dict")

    async def _push_progress_batch(
        self,
        user_id: UUID,
        progress: list[ProgressPushItem],
        mode: str,
    ) -> None:
        """Đẩy tiến độ theo lô, giữ nguyên ngữ nghĩa từng mục cũ.

        Trước đây mỗi mục tốn 3 query tuần tự (kiểm từ, đọc tiến độ
        cũ, ghi) — production mỗi query ~0,4s nên lô 100 mục ~120s.
        Nay: kiểm từ Kho qua RAM cache, phần trượt RAM mới 1 query
        IN (từ nháp không vào RAM vẫn kiểm đúng ở DB); từ tự tạo
        1 query IN; tiến độ cũ 1 SELECT theo đích; ghi bulk
        add_range/update_range flush một lần. Mục vẫn xử lý tuần
        tự trong bộ nhớ theo thứ tự đầu vào nên mục trùng đích ở
        sau thấy dòng mục trước vừa tạo/sửa, đúng như bản cũ.
        Mục trỏ tới từ không tồn tại / từ tự tạo của user khác thì
        bỏ qua, không tạo dòng mồ côi, không hỏng cả lô.
        """
        if not progress:
            return
        word_ids = list(
            dict.fromkeys(
                item.word_id for item in progress if item.word_id
            )
        )
        custom_ids = list(
            dict.fromkeys(
                item.custom_word_id
                for item in progress
                if item.custom_word_id
            )
        )

        existing_word_ids: set[UUID] = set()
        word_by_id: dict[UUID, Word] = {}
        if word_ids:
            cache_words: dict[UUID, Word] = {}
            if await self._use_cache() and self._cache is not None:
                cache_words = self._cache.words
            word_by_id = {
                wid: cache_words[wid]
                for wid in word_ids if wid in cache_words
            }
            existing_word_ids = set(word_by_id)
            miss_ids = [
                wid for wid in word_ids if wid not in existing_word_ids
            ]
            if miss_ids:
                for word in await self._words.get_many_by_ids(miss_ids):
                    word_by_id[word.id] = word
                    existing_word_ids.add(word.id)
        custom_by_id: dict[UUID, CustomWord] = {}
        if custom_ids:
            custom_by_id = {
                custom.id: custom
                for custom in await self._custom_words.get_many_by_ids(
                    custom_ids
                )
            }

        valid_word_ids = [
            wid for wid in word_ids if wid in existing_word_ids
        ]
        valid_custom_ids = [
            cid
            for cid in custom_ids
            if cid in custom_by_id
            and custom_by_id[cid].user_id == user_id
        ]
        by_target: dict[
            tuple[UUID | None, UUID | None], LearningProgress
        ] = {}
        if valid_word_ids or valid_custom_ids:
            for row in await self._progress.list_by_user_targets(
                user_id,
                word_ids=valid_word_ids,
                custom_word_ids=valid_custom_ids,
            ):
                by_target[(row.word_id, row.custom_word_id)] = row

        awards: list[tuple] = []
        history_rows: list[GradeHistory] = []
        history_events: set[str] = set()
        ranking_eligible = 0
        new_rows: list[LearningProgress] = []
        changed_rows: list[LearningProgress] = []
        new_keys: set[tuple[UUID | None, UUID | None]] = set()
        changed_keys: set[tuple[UUID | None, UUID | None]] = set()

        def mark_changed(key, row) -> None:
            if key not in new_keys and key not in changed_keys:
                changed_rows.append(row)
                changed_keys.add(key)

        for item in progress:
            assert item.last_marked_at is not None
            if item.word_id is not None:
                if item.word_id not in existing_word_ids:
                    continue
            else:
                custom = custom_by_id.get(item.custom_word_id)  # type: ignore[arg-type]
                if custom is None or custom.user_id != user_id:
                    continue
            key = (item.word_id, item.custom_word_id)
            existing = by_target.get(key)
            # Khóa dedupe chuẩn hóa như grading/ranking: thừa
            # khoảng trắng hai đầu vẫn là cùng sự kiện, toàn
            # khoảng trắng coi như sync thường (0 điểm).
            item.client_event_id = clean_client_event_id(
                item.client_event_id
            )
            graded_at = item.graded_at or item.last_marked_at
            # Snapshot/event cua lan cham da rollback: khong hoi sinh.
            if (item.client_event_id and self._grade_history is not None):
                prior = await self._grade_history.get_by_event(
                    user_id, item.client_event_id)
                if prior is not None and prior.rolled_back_at is not None:
                    continue
            # Luat moi 16/12/2026: truoc han MOI muc/snapshot doi
            # muc bi chan rieng item, khong history/ranking/doi
            # server; item khac trong batch van ap. Merge dang
            # nhap cung khong ngoai le cho item cham truoc han.
            repeat_before_due = (
                existing is not None
                and is_grade_before_due(
                    last_marked_at=existing.last_marked_at,
                    stability=existing.stability, at=graded_at)
                and (
                    item.grade in ("again", "hard", "good")
                    or (mode != "merge"
                        and item.last_marked_at
                        > existing.last_marked_at)
                )
            )
            # Vòng 2 22:57 15/12/2026 (ca arigatou): spam luân
            # phiên offline gộp thành một sự kiện sync mang
            # snapshot của nhiều lần lật; khóa phiên không có
            # transition để đọc nên lọt. Backend chốt: item có
            # grade -> mastery/reps/ever suy từ transition của
            # trạng thái server + đúng một grade, D/S kẹp về
            # FSRS server tính; snapshot không grade trước hạn
            # không ghi đè server; dòng mới không grade reps<=1
            # kẹp về FSRS khởi tạo của mức đó.
            graded_item = (
                item.grade in ("again", "hard", "good")
                and bool(item.client_event_id)
            )
            if graded_item and not repeat_before_due:
                if (
                    existing is not None
                    and item.grade == "hard"
                    and existing.ever_known
                ):
                    # 50-50 cho từ đã từng thuộc: server từ chối
                    # như grading, giữ nguyên dòng server.
                    repeat_before_due = True
                elif (
                    existing is None
                    or graded_at > existing.last_marked_at
                ):
                    prev_d = (
                        float(existing.difficulty)
                        if existing is not None
                        and existing.difficulty is not None else None
                    )
                    prev_s = (
                        float(existing.stability)
                        if existing is not None
                        and existing.stability is not None else None
                    )
                    anchor_at = (
                        fsrs_due_at(existing.last_marked_at, prev_s)
                        if existing is not None else graded_at
                    )
                    elapsed_days = (
                        (anchor_at - existing.last_marked_at)
                        .total_seconds() / 86400
                        if existing is not None else None
                    )
                    (
                        item.mastery_level, item.reps, item.ever_known,
                    ) = grade_transition(
                        existing.mastery_level if existing else None,
                        existing.reps if existing else 0,
                        existing.ever_known if existing else False,
                        item.grade,
                    )
                    item.difficulty, item.stability = clamp_client_fsrs(
                        prev_d, prev_s, elapsed_days, item.grade,
                        item.difficulty, item.stability,
                    )
                    item.last_marked_at = anchor_at
            elif not graded_item and not repeat_before_due:
                if existing is not None and mode != "merge":
                    # Snapshot không grade: cùng mức trước hạn mà
                    # D/S/last lệch = cache cũ/độc, giữ server;
                    # đổi mức thì suy grade và kẹp D/S về đúng một
                    # transition từ trạng thái server (spam offline
                    # gộp không mang D/S nhiều lần lật qua được).
                    # Merge đăng nhập là người dùng xác nhận gộp
                    # tường minh nên giữ ngữ nghĩa Q4, chỉ kẹp biên.
                    if (
                        item.mastery_level == existing.mastery_level
                        and existing.stability is not None
                        and item.last_marked_at
                        > existing.last_marked_at
                        and item.last_marked_at
                        < fsrs_due_at(
                            existing.last_marked_at, existing.stability
                        )
                    ):
                        repeat_before_due = True
                    elif item.mastery_level != existing.mastery_level:
                        grade_by_mastery = {
                            "known": "good", "half": "hard",
                            "unknown": "again", "forgotten": "again",
                        }
                        inferred = grade_by_mastery.get(
                            item.mastery_level
                        )
                        if inferred is not None:
                            prev_d = (
                                float(existing.difficulty)
                                if existing.difficulty is not None
                                else None
                            )
                            prev_s = (
                                float(existing.stability)
                                if existing.stability is not None
                                else None
                            )
                            elapsed_days = (
                                (item.last_marked_at
                                 - existing.last_marked_at)
                                .total_seconds() / 86400
                            )
                            item.difficulty, item.stability = (
                                clamp_client_fsrs(
                                    prev_d, prev_s, elapsed_days,
                                    inferred, item.difficulty,
                                    item.stability,
                                )
                            )
                    if item.difficulty is not None:
                        item.difficulty = min(
                            10.0, max(1.0, float(item.difficulty))
                        )
                    if item.stability is not None:
                        item.stability = min(
                            36500.0, max(0.1, float(item.stability))
                        )
                elif existing is None and (item.reps or 0) <= 1:
                    grade_by_mastery = {
                        "known": "good", "half": "hard",
                        "unknown": "again", "forgotten": "again",
                    }
                    init_grade = grade_by_mastery.get(item.mastery_level)
                    if init_grade is not None:
                        item.difficulty, item.stability = (
                            clamp_client_fsrs(
                                None, None, None, init_grade,
                                item.difficulty, item.stability,
                            )
                        )
            # Sự kiện chấm hàng đợi local: chỉ tính điểm khi bản
            # client mới hơn bản server (hoặc dòng mới), từ Kho đang
            # hiện, có client_event_id để dedupe gửi lại. Sync
            # thường không grade/event -> 0 điểm như cũ; custom 0.
            if (
                not repeat_before_due
                and item.word_id is not None
                and item.grade in ("again", "hard", "good")
                and item.client_event_id
                and not getattr(word_by_id.get(item.word_id),
                                "is_deleted", False)
                and (
                    existing is None
                    or item.last_marked_at > existing.last_marked_at
                )
            ):
                ranking_eligible += 1
                awards.append((
                    item.word_id, item.grade,
                    existing.mastery_level if existing else None,
                    existing.ever_known if existing else False,
                    existing.last_marked_at if existing else None,
                    graded_at, item.client_event_id,
                ))
            # Lịch sử chấm lưu hết: sự kiện chấm thật từ hàng đợi
            # local (grade + client_event_id) ghi một dòng source=
            # sync, kể cả khi tiến độ máy này cũ hơn máy kia đã
            # sync trước (lưu hết mỗi lần chấm) và kể cả custom/từ
            # đã xóa mềm. Sync thường không grade/event không sinh
            # lịch sử giả. Trùng event trong lô/sync lại: bỏ qua.
            if (
                not repeat_before_due
                and item.grade in ("again", "hard", "good")
                and item.client_event_id
                and item.client_event_id not in history_events
            ):
                history_events.add(item.client_event_id)
                target = (
                    word_by_id.get(item.word_id)
                    if item.word_id is not None
                    else custom_by_id.get(item.custom_word_id)
                )
                history_rows.append(GradeHistory(
                    user_id=user_id,
                    word_id=item.word_id,
                    custom_word_id=item.custom_word_id,
                    written_form_snapshot=(
                        target.written_form if target else ""
                    ),
                    reading_snapshot=(
                        target.reading if target else ""
                    ),
                    grade=item.grade,
                    mastery_before=(
                        existing.mastery_level
                        if existing is not None
                        and item.last_marked_at
                        > existing.last_marked_at
                        else None
                    ),
                    mastery_after=(
                        existing.mastery_level
                        if repeat_before_due and existing is not None
                        else item.mastery_level
                    ),
                    difficulty_before=(
                        float(existing.difficulty)
                        if existing is not None
                        and existing.difficulty is not None
                        and item.last_marked_at
                        > existing.last_marked_at
                        else None
                    ),
                    difficulty_after=(
                        float(existing.difficulty)
                        if repeat_before_due
                        and existing is not None
                        and existing.difficulty is not None
                        else item.difficulty
                    ),
                    stability_before=(
                        float(existing.stability)
                        if existing is not None
                        and existing.stability is not None
                        and item.last_marked_at
                        > existing.last_marked_at
                        else None
                    ),
                    stability_after=(
                        float(existing.stability)
                        if repeat_before_due
                        and existing is not None
                        and existing.stability is not None
                        else item.stability
                    ),
                    reps_before=(
                        existing.reps
                        if existing is not None
                        and item.last_marked_at
                        > existing.last_marked_at
                        else None
                    ),
                    reps_after=(
                        existing.reps
                        if repeat_before_due and existing is not None
                        else item.reps
                    ),
                    source=getattr(item, "source", None) or "sync",
                    client_event_id=item.client_event_id,
                    graded_at=graded_at,
                    anchor_at=item.last_marked_at,
                    last_marked_before=(
                        existing.last_marked_at
                        if existing is not None
                        and item.last_marked_at
                        > existing.last_marked_at else None),
                    ever_known_before=(
                        existing.ever_known
                        if existing is not None
                        and item.last_marked_at
                        > existing.last_marked_at else None),
                ))
            if existing is None:
                row = LearningProgress(
                    user_id=user_id,
                    word_id=item.word_id,
                    custom_word_id=item.custom_word_id,
                    mastery_level=item.mastery_level,
                    last_marked_at=item.last_marked_at,
                    reps=item.reps,
                    difficulty=item.difficulty,
                    stability=item.stability,
                    ever_known=item.ever_known,
                    updated_at=datetime.now(timezone.utc),
                )
                by_target[key] = row
                new_rows.append(row)
                new_keys.add(key)
                continue
            if repeat_before_due:
                # Truoc han: giu nguyen toan phan dong server.
                pass
            elif mode == "merge":
                # Q4 (§6.4.1) gộp theo trường, chỉ cho đồng bộ lúc
                # đăng nhập qua modal: bên mới nhất theo
                # last_marked_at (bằng mốc DB thắng) cho mastery/
                # difficulty/stability không tính lại; reps MAX trừ
                # khi mastery mới nhất forgotten thì lấy reps bên
                # mới nhất; last_marked_at MAX; ever_known OR.
                client_newer = (
                    item.last_marked_at > existing.last_marked_at
                )
                if client_newer:
                    newest_mastery = item.mastery_level
                    newest_reps = item.reps
                else:
                    newest_mastery = existing.mastery_level
                    newest_reps = existing.reps
                merged_reps = (
                    newest_reps
                    if newest_mastery == "forgotten"
                    else max(item.reps, existing.reps)
                )
                merged_last = max(
                    item.last_marked_at, existing.last_marked_at
                )
                merged_ever = item.ever_known or existing.ever_known
                if client_newer:
                    existing.mastery_level = item.mastery_level
                    existing.difficulty = item.difficulty
                    existing.stability = item.stability
                existing.last_marked_at = merged_last
                existing.reps = merged_reps
                existing.ever_known = merged_ever
                existing.updated_at = datetime.now(timezone.utc)
                mark_changed(key, existing)
            elif item.last_marked_at > existing.last_marked_at:
                # newer_wins: chỉ ghi đè khi client mới hơn, bằng
                # mốc giữ server (đẩy lại cùng dữ liệu không đổi).
                existing.mastery_level = item.mastery_level
                existing.last_marked_at = item.last_marked_at
                existing.reps = item.reps
                existing.difficulty = item.difficulty
                existing.stability = item.stability
                existing.ever_known = (
                    item.ever_known or existing.ever_known
                )
                existing.updated_at = datetime.now(timezone.utc)
                mark_changed(key, existing)

        if self._grade_history is not None:
            for history_row in history_rows:
                await self._grade_history.add_if_absent(history_row)
        if new_rows:
            await self._progress.add_range(new_rows)
        if changed_rows:
            await self._progress.update_range(changed_rows)
        # Cảnh báo mất điểm âm thầm (sự cố 13/12 #504: recorder
        # thiếu ở get_sync_service nên sync gộp progress mà không
        # ghi ranking_events, không ai biết). Đủ điều kiện tính
        # điểm mà recorder None -> log ERROR để giám sát bắt được;
        # không ghi user/word/event id vào log.
        if ranking_eligible and self._ranking is None:
            _log.error(
                "ranking_alert sync_push eligible=%d "
                "recorder_missing=1 points_not_recorded=1",
                ranking_eligible,
            )
            awards = []
        for (wid, grade, prev_mastery, prev_ever, prev_marked,
             marked, event_id) in awards:
            points = await self._ranking.record_grade(
                user_id=user_id, word_id=wid, grade=grade,
                existing_mastery=prev_mastery, ever_known=prev_ever,
                last_marked_at=prev_marked, now=marked,
                client_event_id=event_id,
            )
            for history_row in history_rows:
                if history_row.client_event_id == event_id:
                    history_row.ranking_points = int(points or 0)

    async def _push_rollback(self, user_id, rb) -> None:
        """Rollback sync: xung dot/idempotent bo qua item, khong
        fail batch; khoi phuc snapshot before nhu grading."""
        rb_id = clean_client_event_id(rb.rollback_event_id)
        expected = clean_client_event_id(rb.expected_client_event_id)
        if not rb_id or (rb.word_id is None) == (rb.custom_word_id is None):
            return
        if self._grade_history is None:
            return
        if await self._grade_history.get_by_rollback_event(
                user_id, rb_id) is not None:
            return
        if rb.word_id is not None:
            existing = await self._progress.get_by_user_word(
                user_id, rb.word_id, for_update=True)
        else:
            existing = await self._progress.get_by_user_custom_word(
                user_id, rb.custom_word_id, for_update=True)
        latest = await self._grade_history.latest_for_target(
            user_id, word_id=rb.word_id,
            custom_word_id=rb.custom_word_id, for_update=True,
            include_void=True)
        if (latest is None or existing is None
                or latest.rolled_back_at is not None):
            return
        if expected and latest.client_event_id != expected:
            return
        now = datetime.now(timezone.utc)
        if latest.mastery_before is None:
            await self._progress.hard_delete(existing)
        else:
            if (latest.last_marked_before is None
                    or latest.ever_known_before is None):
                return
            existing.mastery_level = latest.mastery_before
            existing.reps = latest.reps_before
            existing.difficulty = latest.difficulty_before
            existing.stability = latest.stability_before
            existing.ever_known = latest.ever_known_before
            existing.last_marked_at = latest.last_marked_before
            existing.updated_at = now
            await self._progress.update(existing)
        latest.rolled_back_at = now
        latest.rollback_event_id = rb_id
        if (rb.word_id is not None and self._ranking is not None
                and hasattr(self._ranking, "record_rollback")):
            await self._ranking.record_rollback(
                user_id=user_id, word_id=rb.word_id,
                points=getattr(latest, "ranking_points", 0) or 0,
                graded_at=latest.graded_at, rollback_event_id=rb_id)
        add_audit_in_tx(
            self._session, actor_id=user_id, action="grade_rollback",
            target_type="grade_history", target_id=str(latest.id),
            summary={"client_event_id": latest.client_event_id,
                     "rollback_event_id": rb_id})

    async def _push_state_guarded(
        self, user_id: UUID, item: StatePushItem
    ) -> None:
        # Race scope mới trong lô (tồn dư #948): kiểm trước trống,
        # máy khác insert PK (user_id, scope_key) trước -> thua
        # IntegrityError. Savepoint từng mục: chỉ rollback mục
        # này, đọc lại dòng người thắng và gộp newer-wins như
        # đường thường; progress/custom/states còn lại trong lô
        # giữ nguyên atomic, không rollback/phát lại nguyên lô
        # (thử lại nguyên lô ở push() vẫn là lưới cuối cho race
        # progress/custom và IntegrityError dai dẳng ở lần hai).
        try:
            async with self._session.begin_nested():
                await self._push_state(user_id, item)
        except IntegrityError:
            await self._push_state(user_id, item)

    async def _push_state(
        self, user_id: UUID, item: StatePushItem
    ) -> None:
        if item.guide_seen is not None:
            merged = dict(item.checkpoint or {})
            merged["guide_seen"] = bool(item.guide_seen)
            item.checkpoint = merged
        # Client cũ chỉ gửi checkpoint: suy khóa/bài đang học V15.
        if isinstance(item.checkpoint, dict):
            for field, key in (
                ("current_course_id", "course_id"),
                ("current_lesson_id", "lesson_id"),
            ):
                if getattr(item, field) is None and item.checkpoint.get(key):
                    try:
                        setattr(item, field, UUID(str(item.checkpoint[key])))
                    except (ValueError, TypeError):
                        pass
        # Id khóa/bài đã xóa hẳn (cache máy cũ) -> None như ON DELETE
        # SET NULL, tránh FK violation làm hỏng cả lô sync atomic
        # (progress đi kèm mất theo, retry nguyên lô mãi không qua).
        # Dòng còn kể cả xóa mềm/tắt thì FK thỏa, giữ id.
        for fields, repo in (
            (("current_course_id", "grammar_course_id"), self._courses),
            (("current_lesson_id", "grammar_lesson_id"), self._lessons),
        ):
            ids = list(dict.fromkeys(
                getattr(item, f) for f in fields if getattr(item, f)
            ))
            if not ids:
                continue
            alive = {
                row.id
                for row in await repo.get_many_by_ids(
                    ids, include_deleted=True, include_inactive=True
                )
            }
            for f in fields:
                if getattr(item, f) is not None and getattr(item, f) not in alive:
                    setattr(item, f, None)
        existing = await self._study_states.get_by_user_scope(
            user_id, item.scope_key
        )
        if existing is None:
            # Race né trần scope qua sync: khóa tạo theo user
            # (cùng khóa đường PUT states) rồi tra lại — lượt thua
            # gộp lên dòng người thắng hoặc đếm trần sau commit.
            await self._study_states.lock_create(user_id)
            existing = await self._study_states.get_by_user_scope(
                user_id, item.scope_key
            )
        # Đóng dấu updated_at bằng giờ client (mốc gộp) thay vì để
        # onupdate ở model tự đổi — như Feedback (bài học 10/12):
        # onupdate làm expire cột sau flush, serialize response phải
        # lazy-load ngoài async context thì 500. Đóng dấu bằng
        # Python thì entity trả về mang sẵn giá trị.
        assert item.updated_at is not None
        if existing is None:
            # Audit đợt 4: trần scope/user không vòng qua sync —
            # scope mới vượt trần bị bỏ, scope đã có vẫn gộp.
            rows = await self._study_states.list_by_user(
                user_id, limit=MAX_STUDY_STATE_SCOPES_PER_USER
            )
            if len(rows) >= MAX_STUDY_STATE_SCOPES_PER_USER:
                return
            await self._study_states.add(
                UserStudyState(
                    user_id=user_id,
                    scope_key=item.scope_key,
                    current_word_id=item.current_word_id,
                    current_course_id=item.current_course_id,
                    current_lesson_id=item.current_lesson_id,
                    grammar_course_id=item.grammar_course_id,
                    grammar_lesson_id=item.grammar_lesson_id,
                    # V19 NOT NULL: client khong gui (None) thi mac dinh
                    # mo (False) — ghi explicit None se 500 khi tao dong
                    # moi (modal dong bo merge 11/12).
                    sidebar_is_collapsed=bool(item.sidebar_is_collapsed),
                    selected_lesson_ids=(
                        [str(x) for x in item.selected_lesson_ids]
                        if getattr(item, "selected_lesson_ids", None)
                        else None
                    ),
                    checkpoint=item.checkpoint,
                    write_mode=item.write_mode,
                    sound_on=item.sound_on,
                    sound_volume=item.sound_volume,
                    updated_at=item.updated_at,
                )
            )
            return
        server_time = existing.updated_at
        if server_time is None or item.updated_at > server_time:
            existing.current_word_id = item.current_word_id
            existing.current_course_id = item.current_course_id
            existing.current_lesson_id = item.current_lesson_id
            existing.grammar_course_id = item.grammar_course_id
            existing.grammar_lesson_id = item.grammar_lesson_id
            # None = client khong gui: giu nguyen trang thai sidebar tren
            # tai khoan, khong ghi null vao cot NOT NULL.
            if item.sidebar_is_collapsed is not None:
                existing.sidebar_is_collapsed = item.sidebar_is_collapsed
            if getattr(item, "selected_lesson_ids", None) is not None:
                existing.selected_lesson_ids = [
                    str(x) for x in item.selected_lesson_ids
                ]
            existing.checkpoint = item.checkpoint
            existing.write_mode = item.write_mode
            existing.sound_on = item.sound_on
            existing.sound_volume = item.sound_volume
            existing.updated_at = item.updated_at
            await self._study_states.update(existing)

    # -- Quét toàn bộ theo trang ---------------------------------------

    @staticmethod
    def _changed(row: Word | CustomWord, since: datetime) -> bool:
        if row.created_at is not None and row.created_at >= since:
            return True
        edited_at = getattr(row, "edited_at", None)
        return edited_at is not None and edited_at >= since

    async def _all_courses(self) -> list[Course]:
        return await self._page(
            lambda o, l: self._courses.list(
                offset=o, limit=l, only_public=True
            )
        )

    async def _all_lessons(self) -> list[Lesson]:
        return await self._page(
            lambda o, l: self._lessons.list(
                offset=o, limit=l, only_public=True
            )
        )

    async def _all_words(
        self, *, include_deleted: bool = False
    ) -> list[Word]:
        return await self._page(
            lambda o, l: self._words.list(
                offset=o,
                limit=l,
                include_deleted=include_deleted,
                only_public=True,
            )
        )

    async def _all_occurrences(self) -> list[WordOccurrence]:
        return await self._page(
            lambda o, l: self._occurrences.list(
                offset=o, limit=l, only_public=True
            )
        )

    async def _all_grammar_points(self) -> list[GrammarPoint]:
        return await self._page(
            lambda o, l: self._grammar_points.list(
                offset=o, limit=l, only_public=True
            )
        )

    async def _all_custom_words(self, user_id: UUID) -> list[CustomWord]:
        rows = await self._page(
            lambda o, l: self._custom_words.list_by_user(
                user_id, offset=o, limit=l, include_deleted=True
            )
        )
        # Nguồn từ liên kết: khóa + bài + Rikai/Katsudoo thật từ
        # occurrence đầu tiên của từ Kho (Giám đốc giao 11/12).
        linked_ids = {r.word_id for r in rows if r.word_id}
        if linked_ids:
            occurrences = await self._all_occurrences()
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
            word_lesson = {}
            for occ in occurrences:
                if occ.word_id in linked_ids:
                    word_lesson.setdefault(occ.word_id, occ.lesson_id)
            for row in rows:
                lesson = lessons.get(word_lesson.get(row.word_id))
                course = (
                    courses.get(lesson.course_id) if lesson else None
                )
                row.source_course = (
                    (course.code or course.name) if course else None
                )
                row.source_course_id = course.id if course else None
                row.source_lesson_name = lesson.name if lesson else None
                row.source_lesson_id = lesson.id if lesson else None
                row.source_book_type = (
                    lesson.book_type if lesson else None
                )
        return rows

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
