"""WordService — từ tự tạo, liên kết, bầu cử, xóa — Marubatsu (Phần 3 §5).

Luật đã duyệt áp ở đây:
- Đ16 (§5.2): custom trùng custom → BÁO TRƯỚC KHI LƯU, user chọn
  giữ cũ hay lấy cách viết + nghĩa mới (hộp chọn hiện cả 2 bản dịch,
  mặc định lấy bản dịch mới); trùng Kho bài khác → thêm link (không
  chặn) — admin: thêm occurrence (link chung), nếu user đã có từ tự
  tạo trùng cặp thì chuyển nó thành link luôn (không để vừa custom
  vừa link), thêm link ở cả bài đang tạo khi khác bài cũ; user: link
  riêng qua custom_words.word_id, không chèn occurrence (A, Đ16
  điểm 5); trùng Kho cùng bài → user thường CHẶN, admin
  2 lựa chọn (giữ Kho thành link / sửa thẳng từ Kho); admin ở bài
  khác CHỈ thêm link tự động (đã chốt 09/12 ~11:46).
- Đ23: tạo lại từ tự tạo đã xóa mềm cùng cặp → khôi phục dòng cũ
  (giữ tiến độ), không chèn dòng mới — UNIQUE (user_id,
  written_form, reading) cấm 2 dòng cùng cặp kể cả dòng đã xóa mềm.
- Đ4-a (§5.2 (b)): thành link thì GỘP tiến độ — từ Kho giữ tiến độ
  của nó nếu đã có; chỉ khi chưa có thì lấy nguyên dòng của từ tự tạo.
- Đ17 (§5.2 (c), sửa lại ~10:35): thành link thì nghĩa tự tạo BỎ
  như live — link chỉ hiện nghĩa từ gốc.
- Đ18 (§5.2 (d1)): trùng tiềm ẩn xuất hiện sau (khôi phục từ xóa mềm
  / Kho thêm mới / admin sửa Kho thành cặp đã có) → chuyển thành
  link NGAY lúc đó.
- Đ5 (§5.3): gỡ occurrence gốc mà còn link → BẦU CỬ (link sớm nhất
  theo L2 thành gốc mới, giữ id, chỉ đổi `lesson_id`); hết link →
  xóa hẳn từ + tiến độ. Xóa mềm / xóa hẳn khỏi Kho / xóa hẳn từ
  đang xóa mềm đều KHÔNG bầu cử.
- Đ22 (§5.3 (a)): xóa mềm từ gốc — KHÔNG bầu cử, link giữ nguyên.
- Đ23 (§5.3 (c)): user xóa từ tự tạo — XÓA MỀM, giữ tiến độ.

Luồng trùng 2 bước: lần gọi đầu KHÔNG kèm lựa chọn thì service chỉ
KIỂM TRA rồi trả về kết quả mô tả xung đột (không lưu gì) để giao
diện hiện hộp chọn; lần gọi sau kèm lựa chọn thì áp dụng.

Quyền admin: service nhận cờ `is_admin` (router sau này suy ra từ
claims JWT, §7.9); service kiểm tra lại cờ trước mọi thao tác admin.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal, Protocol
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Course,
    CustomWord,
    Lesson,
    Word,
    WordOccurrence,
)
from app.repositories.protocols import (
    CourseRepository,
    CustomWordRepository,
    LearningProgressRepository,
    LessonRepository,
    UserStudyStateRepository,
    WordCharacterRepository,
    WordKanjiRepository,
    WordOccurrenceRepository,
    WordRepository,
)
from app.constants import MAX_CUSTOM_WORDS_PER_USER

from .common import ServiceBase, atomic, has_format_chars
from .errors import (
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from .hard_delete_tombstones import record_hard_deleted
from .origin_lesson import course_order_key, lesson_order_key

CustomDuplicateChoice = Literal["keep", "replace"]
MeaningChoice = Literal["new", "old"]


def _validate_word_pair(written_form: str, reading: str) -> None:
    if not written_form or not reading:
        raise ValidationError(
            "Mặt chữ và cách đọc không được trống.",
            reason="word_empty",
        )
    # Ky tu dinh dang vo hinh/bidi (Cf) lot vao cap tu thi tu
    # nhin giong het tu da co nhung khac chuoi: ne kiem trung
    # theo mat chu, tach dong custom/tien do/counts, tra cap
    # sach khong khop. Chan truoc moi mutation, khong tu sua.
    if has_format_chars(written_form) or has_format_chars(reading):
        raise ValidationError(
            "Mặt chữ và cách đọc không được chứa ký tự "
            "định dạng vô hình.",
            reason="word_format_chars",
        )


def _validate_meaning(meaning: str | None) -> None:
    # Nghia chua Cf (zero-width/BOM/bidi) thi nghia toan Cf qua
    # kiem trong hien the trong, bidi dao chieu hien thi nghia
    # tren the hoc/tra cuu. Chan truoc moi mutation, khong tu sua
    # duong truc tiep (sync thi loai Cf, xem sync.py).
    if meaning and has_format_chars(meaning):
        raise ValidationError(
            "Nghĩa không được chứa ký tự định dạng vô hình.",
            reason="meaning_format_chars",
        )


@dataclass
class CustomWordDuplicateInfo:
    """Thông tin hộp chọn trùng custom (Đ16): hiện cả bản cũ + mới."""

    old_custom_word: CustomWord
    new_written_form: str
    new_reading: str
    new_meaning: str | None
    new_lesson_id: UUID


@dataclass
class CustomWordResult:
    """Kết quả tạo/sửa từ tự tạo.

    kind:
    - "created": đã lưu từ tự tạo mới.
    - "linked": đã thành link tới từ Kho — admin: thêm occurrence nếu
      chưa có (link chung, ai cũng thấy); user: link riêng qua
      custom_words.word_id, không chèn occurrence (A, Đ16 điểm 5).
      Trùng Kho cùng bài (a1) cũng thành link, không chèn occurrence
      mới (occurrence đã có sẵn).
    - "blocked": trùng từ tự tạo cùng bài (điểm 1) — không lưu gì (kèm
      `custom_word` để FE tô sáng dòng cũ). Trùng Kho cùng bài nay
      thành link theo (a1) nên không còn trả blocked từ đường đó;
      giữ kind cho FE/tương thích.
    - "duplicate_custom": trùng từ tự tạo khác — chưa lưu, cần user
      chọn (xem `duplicate`); gọi lại kèm `custom_duplicate_choice`.
    - "kept_custom": user chọn giữ từ tự tạo cũ — không đổi gì.
    - "replaced_custom": user chọn lấy cách viết + nghĩa mới — đã
      cập nhật dòng cũ (bài giữ nguyên bài cũ).
    - "updated": sửa từ tự tạo thành công (không trùng gì).
    - "restored": khôi phục từ tự tạo đã xóa mềm thành công.
    - "blocked_deleted_kho": Admin tạo/sửa trùng written_form với
      từ Kho đã xóa mềm — không lưu, Admin chọn khôi phục bản cũ
      ở Quản trị (business xóa mềm 13/12, không tạo bản thứ hai).
    """

    kind: str
    custom_word: CustomWord | None = None
    word: Word | None = None
    occurrence: WordOccurrence | None = None
    duplicate: CustomWordDuplicateInfo | None = None


@dataclass
class ElectionResult:
    """Kết quả gỡ occurrence gốc (Đ5).

    kind: "elected" (đã bầu gốc mới, giữ id) / "deleted" (hết link,
    đã xóa hẳn từ + tiến độ).

    `word` + `deleted_occurrence_id` là dữ liệu bước 3 cache server
    cần để write-through RAM (router đọc sau khi service commit) —
    KHÔNG đổi response API: `ElectionResultOut` chỉ đọc 3 trường
    trên.
    """

    kind: str
    word_id: UUID
    new_lesson_id: UUID | None = None
    word: Word | None = None
    deleted_occurrence_id: UUID | None = None


@dataclass
class HardDeleteWordImpact:
    """Đếm toàn bộ quan hệ trước hard-delete từ Kho (ma trận quan
    hệ CRUD 13/12): custom link sẽ unlink (giữ dòng custom),
    state gỡ current/checkpoint, kanji/characters/occurrence xóa
    theo, progress mất thật nên phải xác nhận phá hủy riêng."""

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


class WordService(Protocol):
    """Từ tự tạo / liên kết / bầu cử / xóa (Phần 3 §5)."""

    async def create_custom_word(
        self,
        *,
        user_id: UUID,
        lesson_id: UUID,
        written_form: str,
        reading: str,
        meaning: str | None = None,
        is_admin: bool = False,
        custom_duplicate_choice: CustomDuplicateChoice | None = None,
        meaning_choice: MeaningChoice = "new",
    ) -> CustomWordResult:
        """Tạo từ tự tạo — chạy kiểm trùng Kho + trùng custom (§5.2).
        Chưa kèm lựa chọn mà gặp trùng custom thì trả kết quả xung đột,
        KHÔNG lưu gì. Trùng Kho cùng bài (a1): cả user + admin đều
        thành link ngay (Đ16 luật làm lại, anh duyệt 11/12 ~07:03) —
        dùng occurrence đã có sẵn trong bài, không chèn mới."""
        ...

    async def update_custom_word(
        self,
        *,
        user_id: UUID,
        custom_word_id: UUID,
        written_form: str,
        reading: str,
        meaning: str | None = None,
        is_admin: bool = False,
        custom_duplicate_choice: CustomDuplicateChoice | None = None,
        meaning_choice: MeaningChoice = "new",
    ) -> CustomWordResult:
        """Sửa từ tự tạo — cùng luật trùng như tạo mới; từ đã lưu mà
        sửa thành trùng Kho cùng bài (a1) thì cả user + admin đều
        thành link (gộp tiến độ Đ4-a, trỏ lại state, xóa dòng custom;
        Đ16 luật làm lại, anh duyệt 11/12 ~07:03)."""
        ...

    async def list_custom_words(
        self, user_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[CustomWord]:
        """Mọi từ tự tạo của một user."""
        ...

    async def get_custom_word(
        self, user_id: UUID, custom_word_id: UUID
    ) -> CustomWord | None:
        """Một từ tự tạo của user (None nếu không có / không phải của user)."""
        ...

    async def soft_delete_custom_word(
        self, *, user_id: UUID, custom_word_id: UUID
    ) -> CustomWord:
        """User xóa từ của mình — XÓA MỀM, giữ tiến độ (Đ23)."""
        ...

    async def restore_custom_word(
        self, *, user_id: UUID, custom_word_id: UUID
    ) -> CustomWordResult:
        """Khôi phục từ tự tạo đã xóa mềm. Nếu lúc này cặp của nó đã
        trùng từ Kho (xuất hiện sau) thì chuyển thành link (Đ18)."""
        ...

    async def hard_delete_custom_word(
        self, *, user_id: UUID, custom_word_id: UUID
    ) -> None:
        """Xóa hẳn từ tự tạo + tiến độ của nó (chỉ khi xóa tài khoản
        cascade hoặc thao tác xóa hẳn riêng — Đ23)."""
        ...

    async def update_kho_word(
        self,
        *,
        word_id: UUID,
        written_form: str,
        reading: str,
        meaning: str | None = None,
        dictionary_form: str | None = None,
        dictionary_reading: str | None = None,
        part_of_speech: str | None = None,
        aliases: str | None = None,
        is_admin: bool = False,
    ) -> Word:
        """Admin sửa trực tiếp dữ liệu Kho (Đ15). Từ tự tạo nào trùng
        cặp mới thì chuyển thành link ngay (Đ18)."""
        ...

    async def soft_delete_word(
        self, *, word_id: UUID, is_admin: bool = False
    ) -> Word:
        """Xóa mềm từ gốc — KHÔNG bầu cử (Đ22). Chỉ admin."""
        ...

    async def restore_word(
        self, *, word_id: UUID, is_admin: bool = False
    ) -> Word:
        """Khôi phục từ gốc đã xóa mềm — trở lại đúng như cũ (Đ22),
        rồi chuyển các từ tự tạo trùng cặp thành link (Đ18)."""
        ...

    async def remove_origin_occurrence(
        self,
        *,
        word_id: UUID,
        is_admin: bool = False,
        confirm_progress_destruction: bool = False,
    ) -> ElectionResult:
        """Gỡ từ khỏi bài gốc — bầu cử nếu còn link, xóa hẳn nếu hết
        link (Đ5). Chỉ admin / pipeline. Hết link mà còn progress
        thì cần confirm_progress_destruction riêng."""
        ...

    async def preview_hard_delete_word(
        self, *, word_id: UUID, is_admin: bool = False
    ) -> HardDeleteWordImpact:
        """Đếm quan hệ sẽ bị ảnh hưởng, không ghi gì."""
        ...

    async def delete_word_from_kho(
        self,
        *,
        word_id: UUID,
        is_admin: bool = False,
        confirm_progress_destruction: bool = False,
    ) -> HardDeleteWordImpact:
        """Xóa hẳn từ khỏi Kho hoàn toàn — KHÔNG bầu cử (Đ5).
        Còn progress mà chưa xác nhận phá hủy riêng thì chặn bằng
        lỗi nghiệp vụ kèm số đếm, không xóa gì."""
        ...

    async def convert_custom_words_matching_kho_word(
        self, *, word_id: UUID, is_admin: bool = False
    ) -> list[CustomWordResult]:
        """Đ18: chuyển mọi từ tự tạo đang trùng cặp với từ Kho này
        thành link ngay. Import pipeline gọi khi thêm từ Kho mới;
        `restore_word` / `update_kho_word` gọi nội bộ."""
        ...


class DefaultWordService(ServiceBase):
    """Bản cài đặt duy nhất — luật §5 chạy ở đây."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        words: WordRepository,
        occurrences: WordOccurrenceRepository,
        lessons: LessonRepository,
        courses: CourseRepository,
        custom_words: CustomWordRepository,
        progress: LearningProgressRepository,
        study_states: UserStudyStateRepository,
        word_characters: WordCharacterRepository,
        word_kanji: WordKanjiRepository,
    ) -> None:
        super().__init__(session)
        self._words = words
        self._occurrences = occurrences
        self._lessons = lessons
        self._courses = courses
        self._custom_words = custom_words
        self._progress = progress
        self._study_states = study_states
        self._word_characters = word_characters
        self._word_kanji = word_kanji

    # -- Tạo / sửa từ tự tạo ------------------------------------------

    async def _integrity_race_safe(self, factory):
        """Chạy ghi từ, thua race unique thì chạy lại 1 lần.

        Bấm đúp / hai máy cùng thêm một cặp (user_id, written_form,
        reading) từ tự tạo, hoặc hai Admin cùng sửa hai từ Kho
        thành cùng một cặp (written_form, reading): cả hai qua
        kiểm trùng trước, insert/update thua race ném
        IntegrityError thô -> 500 (cùng lớp bug race đăng ký/Admin
        #943/#944, 16/12/2026). Người thắng đã commit mới gây được
        lỗi unique, nên rollback rồi chạy lại đúng một lần: đường
        kiểm trước tự trả blocked/duplicate_custom/linked (từ tự
        tạo) hay ValidationError trùng Kho (sửa Kho) như lần gọi
        thường. Trong savepoint của caller
        (manager_defer_commit) không rollback toàn cục, ném lại để
        caller quyết. Lần hai vẫn IntegrityError thì ném tiếp,
        không lặp vô hạn.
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
    async def create_custom_word(
        self,
        *,
        user_id: UUID,
        lesson_id: UUID,
        written_form: str,
        reading: str,
        meaning: str | None = None,
        is_admin: bool = False,
        custom_duplicate_choice: CustomDuplicateChoice | None = None,
        meaning_choice: MeaningChoice = "new",
    ) -> CustomWordResult:
        return await self._integrity_race_safe(
            lambda: self._save_custom_word(
                user_id=user_id,
                lesson_id=lesson_id,
                written_form=written_form,
                reading=reading,
                meaning=meaning,
                existing=None,
                is_admin=is_admin,
                custom_duplicate_choice=custom_duplicate_choice,
                meaning_choice=meaning_choice,
            )
        )

    @atomic
    async def update_custom_word(
        self,
        *,
        user_id: UUID,
        custom_word_id: UUID,
        written_form: str,
        reading: str,
        meaning: str | None = None,
        is_admin: bool = False,
        custom_duplicate_choice: CustomDuplicateChoice | None = None,
        meaning_choice: MeaningChoice = "new",
    ) -> CustomWordResult:
        async def _update():
            existing = await self._load_own_custom_word(
                user_id, custom_word_id
            )
            if existing.word_id is not None:
                # (A) Đ16 điểm 5: dòng link là CHỈ ĐỌC — sửa cặp sẽ
                # phá vỡ bất biến "cặp của dòng link khớp cặp từ
                # Kho"; sửa nghĩa cũng không có ý nghĩa vì FE hiện
                # nghĩa Kho theo Đ17.
                raise ValidationError(
                    "Từ link tới từ Kho không sửa được — xóa link "
                    "rồi thêm từ tự tạo riêng nếu muốn nghĩa khác.",
                    reason="word_linked_readonly",
                )
            return await self._save_custom_word(
                user_id=user_id,
                lesson_id=existing.lesson_id,
                written_form=written_form,
                reading=reading,
                meaning=meaning,
                existing=existing,
                is_admin=is_admin,
                custom_duplicate_choice=custom_duplicate_choice,
                meaning_choice=meaning_choice,
            )

        return await self._integrity_race_safe(_update)

    async def _save_custom_word(
        self,
        *,
        user_id: UUID,
        lesson_id: UUID,
        written_form: str,
        reading: str,
        meaning: str | None,
        existing: CustomWord | None,
        is_admin: bool,
        custom_duplicate_choice: CustomDuplicateChoice | None,
        meaning_choice: MeaningChoice,
    ) -> CustomWordResult:
        written_form = unicodedata.normalize("NFC", written_form.strip())
        reading = unicodedata.normalize("NFC", reading.strip())
        # Nghĩa toàn khoảng trắng là không có nghĩa (như sync
        # custom đã strip về None); thừa khoảng trắng hai đầu cắt
        # bỏ, khoảng trắng bên trong giữ nguyên. Chuẩn hóa NFC
        # như cặp từ: cùng một nghĩa dạng NFD/NFC không lưu hai
        # dạng tùy client gửi.
        meaning = unicodedata.normalize(
            "NFC", (meaning or "").strip()
        ) or None
        _validate_word_pair(written_form, reading)
        _validate_meaning(meaning)
        lesson = await self._lessons.get_by_id(lesson_id)
        if lesson is None:
            raise NotFoundError(
                "Không có bài học này.", reason="lesson_not_found"
            )
        if existing is None:
            # Race né trần: khóa tạo theo user trước khi tra cặp +
            # đếm, lượt thua đọc trạng thái người thắng đã commit
            # (cặp trùng/trần) như đường tuần tự.
            await self._custom_words.lock_create(user_id)
            # Audit đợt 4: trần tổng custom/user (kể cả xóa mềm —
            # dòng + tiến độ còn giữ DB). Cặp đã có dòng (kể cả
            # xóa mềm/link) thì không tạo dòng mới nên không tính
            # thêm; sửa từ đã có cũng không qua đây.
            pair_row = await self._custom_words.get_by_user_pair(
                user_id, written_form, reading, include_deleted=True
            )
            if pair_row is None:
                rows = await self._custom_words.list_by_user(
                    user_id,
                    limit=MAX_CUSTOM_WORDS_PER_USER,
                    include_deleted=True,
                )
                if len(rows) >= MAX_CUSTOM_WORDS_PER_USER:
                    raise ValidationError(
                        "Bạn đã đạt giới hạn "
                        f"{MAX_CUSTOM_WORDS_PER_USER} từ tự tạo — "
                        "xóa hẳn từ không dùng rồi thêm tiếp."
                    )
        now = datetime.now(timezone.utc)

        # Q2 cache server (V10): kiểm tra trùng Kho chỉ khớp dòng Kho
        # CÔNG KHAI (is_public=true). Dòng Kho nháp/riêng
        # (is_public=false) KHÔNG tính là trùng Kho — code rơi xuống
        # nhánh trùng custom (a2) / tạo mới như thường.
        kho = await self._words.get_by_pair(
            written_form, reading, only_public=True
        )
        if kho is not None:
            if kho.lesson_id == lesson_id:
                # (a1) Trùng Kho cùng bài — luật làm lại (Đ16, anh
                # duyệt 11/12 ~07:03): CẢ user + admin đều thành link,
                # không hộp chọn, không chặn, không sửa Kho trong luồng
                # Bổ sung (sửa Kho chỉ ở trang quản lý PATCH
                # /kho/words). Occurrence trong bài đã có sẵn — chỉ
                # lấy lại, KHÔNG chèn mới.
                occ = await self._occurrences.get_by_lesson_and_word(
                    lesson_id, kho.id
                )
                # Đã có từ tự tạo trùng cặp thì chuyển nó thành link
                # luôn — không để vừa custom vừa link. Link PHẢI có
                # dòng custom `word_id` bền của chính người thêm:
                # danh sách /add-words tải lại chỉ đọc custom-words,
                # không có dòng này thì link biến mất sau reload
                # (Chủ tịch báo 14/12). Admin có từ cũ ở bài khác
                # thì occurrence chung ở bài đó vẫn chèn như cũ.
                target = existing
                if target is None:
                    target = await self._custom_words.get_by_user_pair(
                        user_id, written_form, reading
                    )
                if target is not None and target.lesson_id != lesson_id:
                    await self._ensure_occurrence(target.lesson_id, kho)
                custom = await self._ensure_persistent_link_row(
                    user_id=user_id,
                    lesson_id=lesson_id,
                    written_form=written_form,
                    reading=reading,
                    meaning=meaning,
                    kho=kho,
                    target=target,
                )
                # Bài gốc theo occurrence sớm nhất (13/12): occurrence
                # chung đã có ở bài này, bài gốc lệch muộn hơn thì
                # tính lại về sớm nhất.
                await self._recompute_origin_lesson(kho)
                return CustomWordResult(
                    kind="linked",
                    custom_word=custom,
                    word=kho,
                    occurrence=occ,
                )
            # (b) Trùng Kho bài khác → thêm link (Đ16).
            # Admin: link chung qua occurrence, nghĩa tự tạo bỏ (Đ17).
            # User (A): link riêng qua custom_words.word_id — cặp +
            # nghĩa riêng của user giữ nguyên trên dòng (FE hiện nghĩa
            # Kho theo Đ17, tra từ cache theo word_id).
            # Nếu user đã có từ tự tạo trùng cặp thì chuyển nó thành
            # link luôn (gộp tiến độ Đ4-a) — không để vừa custom vừa
            # link. Từ được thêm vào bài đang tạo nên cũng thêm link
            # ở bài đó khi khác bài của từ tự tạo cũ.
            target = existing
            if target is None:
                target = await self._custom_words.get_by_user_pair(
                    user_id, written_form, reading
                )
            if not is_admin:
                # (A) Đ16 điểm 5: link RIÊNG của user — giữ dòng custom,
                # đặt word_id trỏ từ Kho, KHÔNG chèn occurrence; tiến độ
                # gộp sang từ Kho theo Đ4-a. Từ Kho KHÔNG hiện ở bài đó
                # qua occurrence (đổi nghĩa của "link" so với §5.2 (b)
                # cũ); link riêng về qua /sync/full, chỉ user đó thấy.
                if target is not None:
                    # Cặp + nghĩa trên dòng link là cặp/nghĩa user vừa
                    # nhập (= cặp từ Kho vì đã trùng cặp); lesson_id
                    # giữ nguyên bài của dòng custom.
                    target.written_form = written_form
                    target.reading = reading
                    target.meaning = meaning
                    custom = await self._link_custom_to_kho(
                        user_id, target, kho
                    )
                    return CustomWordResult(
                        kind="linked", custom_word=custom, word=kho
                    )
                # Chưa có từ tự tạo: tạo dòng custom làm link riêng.
                # Từ đã xóa mềm cùng cặp thì khôi phục dòng cũ (Đ23)
                # thay vì chèn mới — UNIQUE cấm 2 dòng cùng cặp.
                deleted = await self._custom_words.get_by_user_pair(
                    user_id, written_form, reading, include_deleted=True
                )
                if deleted is not None and deleted.is_deleted:
                    deleted.lesson_id = lesson_id
                    deleted.word_id = kho.id
                    deleted.meaning = meaning
                    deleted.edited_at = now
                    await self._custom_words.restore(deleted)
                    await self._merge_progress_on_link(
                        user_id, deleted, kho
                    )
                    await self._repoint_study_states(
                        user_id, deleted.id, kho.id
                    )
                    return CustomWordResult(
                        kind="linked", custom_word=deleted, word=kho
                    )
                row = CustomWord(
                    user_id=user_id,
                    lesson_id=lesson_id,
                    written_form=written_form,
                    reading=reading,
                    meaning=meaning,
                    word_id=kho.id,
                )
                row = await self._custom_words.add(row)
                return CustomWordResult(
                    kind="linked", custom_word=row, word=kho
                )
            # Admin: link CHUNG như cũ — chèn occurrence (ai cũng thấy).
            # Nếu Admin đã có từ tự tạo trùng cặp thì occurrence chung
            # ở cả bài của từ cũ lẫn bài đang tạo, gộp tiến độ Đ4-a.
            # Dòng custom KHÔNG xóa nữa mà thành dòng link bền
            # (`word_id`) của Admin để /add-words reload còn thấy;
            # xóa link chỉ xóa mềm dòng này, occurrence chung giữ.
            if target is not None and target.lesson_id != lesson_id:
                await self._ensure_occurrence(target.lesson_id, kho)
            occ = await self._ensure_occurrence(lesson_id, kho)
            custom = await self._ensure_persistent_link_row(
                user_id=user_id,
                lesson_id=lesson_id,
                written_form=written_form,
                reading=reading,
                meaning=meaning,
                kho=kho,
                target=target,
            )
            # Link chung ở bài sớm hơn → bài gốc chuyển về sớm nhất;
            # progress/custom/state theo word ID giữ nguyên.
            await self._recompute_origin_lesson(kho)
            return CustomWordResult(
                kind="linked", custom_word=custom, word=kho, occurrence=occ
            )

        # Business xóa mềm (13/12): Admin tạo mới trùng written_form
        # với bản Kho đã xóa mềm thì CHẶN + báo khôi phục bản cũ,
        # không tạo bản hiện thứ hai (tiến độ/occurrence tách đôi).
        # User thường tạo custom riêng vẫn được (khôi phục Kho sau
        # này Đ18 tự chuyển thành link).
        if is_admin and existing is None:
            deleted_kho = await self._words.get_by_pair(
                written_form,
                reading,
                include_deleted=True,
                only_public=True,
            )
            if deleted_kho is not None and deleted_kho.is_deleted:
                return CustomWordResult(
                    kind="blocked_deleted_kho", word=deleted_kho
                )

        # Không trùng Kho → kiểm trùng từ tự tạo của chính user (a2).
        other = await self._custom_words.get_by_user_pair(
            user_id, written_form, reading
        )
        if other is not None and (
            existing is None or other.id != existing.id
        ):
            if other.lesson_id == lesson_id:
                # Đ16 điểm 1 (anh duyệt 11/12): trùng custom CÙNG bài
                # chặn phẳng — không hộp chọn, không cho keep/replace,
                # kể cả gọi API trực tiếp kèm lựa chọn. Kèm custom_word
                # để FE tô sáng dòng cũ (schema đã có trường này).
                return CustomWordResult(
                    kind="blocked", custom_word=other
                )
            if custom_duplicate_choice is None:
                return CustomWordResult(
                    kind="duplicate_custom",
                    duplicate=CustomWordDuplicateInfo(
                        old_custom_word=other,
                        new_written_form=written_form,
                        new_reading=reading,
                        new_meaning=meaning,
                        new_lesson_id=lesson_id,
                    ),
                )
            if custom_duplicate_choice == "keep":
                return CustomWordResult(
                    kind="kept_custom", custom_word=other
                )
            # replace: cặp giống nhau nên chỉ nghĩa đổi được; bài giữ nguyên.
            if meaning_choice == "new":
                other.meaning = meaning
            other.edited_at = now
            await self._custom_words.update(other)
            if existing is not None and (
                existing.lesson_id != other.lesson_id
            ):
                # Điểm 3 (Đ16): luồng sửa chọn "lấy mới" trùng custom
                # KHÁC bài — gộp tiến độ sang từ khác (Đ4-a) rồi xóa
                # hẳn từ đang sửa. Trùng CÙNG bài không vào đây (điểm 1
                # chặn phẳng trước đó); giữ nguyên hành vi cũ cho tới
                # khi điểm 1 lên dev.
                await self._merge_progress_custom_to_custom(
                    user_id, existing, other
                )
                await self._repoint_study_states(
                    user_id, existing.id, other.id
                )
                await self._custom_words.hard_delete(existing)
            return CustomWordResult(
                kind="replaced_custom", custom_word=other
            )

        if existing is not None:
            existing.written_form = written_form
            existing.reading = reading
            existing.meaning = meaning
            existing.edited_at = now
            await self._custom_words.update(existing)
            return CustomWordResult(kind="updated", custom_word=existing)
        # Từ tự tạo đã xóa mềm mà thêm lại cùng cặp: khôi phục dòng cũ
        # (giữ tiến độ — Đ23) thay vì chèn dòng mới — UNIQUE (user_id,
        # written_form, reading) cấm 2 dòng cùng cặp kể cả dòng đã
        # xóa mềm nên chèn mới sẽ lỗi. Bài + nghĩa lấy theo lần thêm
        # này.
        deleted = await self._custom_words.get_by_user_pair(
            user_id, written_form, reading, include_deleted=True
        )
        if deleted is not None and deleted.is_deleted:
            deleted.lesson_id = lesson_id
            deleted.meaning = meaning
            deleted.edited_at = now
            await self._custom_words.restore(deleted)
            return CustomWordResult(kind="restored", custom_word=deleted)
        row = CustomWord(
            user_id=user_id,
            lesson_id=lesson_id,
            written_form=written_form,
            reading=reading,
            meaning=meaning,
        )
        row = await self._custom_words.add(row)
        return CustomWordResult(kind="created", custom_word=row)

    # -- Đọc / xóa mềm / khôi phục từ tự tạo ---------------------------

    async def list_custom_words(
        self, user_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[CustomWord]:
        return await self._custom_words.list_by_user(
            user_id, offset=offset, limit=limit
        )

    async def get_custom_word(
        self, user_id: UUID, custom_word_id: UUID
    ) -> CustomWord | None:
        row = await self._custom_words.get_by_id(custom_word_id)
        if row is None or row.user_id != user_id:
            return None
        return row

    @atomic
    async def soft_delete_custom_word(
        self, *, user_id: UUID, custom_word_id: UUID
    ) -> CustomWord:
        row = await self._load_own_custom_word(user_id, custom_word_id)
        if getattr(row, "is_deleted", False):
            raise ValidationError(
                "Từ bổ sung này đã bị xóa trước đó.",
                reason="word_already_deleted",
            )
        # Đóng dấu edited_at để delta đồng bộ bắt được lần xóa (§1.1).
        row.edited_at = datetime.now(timezone.utc)
        await self._custom_words.delete(row)  # Đ23: xóa mềm, giữ tiến độ.
        return row

    @atomic
    async def restore_custom_word(
        self, *, user_id: UUID, custom_word_id: UUID
    ) -> CustomWordResult:
        # Race chuyển trạng thái: khóa dòng trước khi kiểm
        # is_deleted — khôi phục chạy đua xóa hẳn phải thấy dòng
        # người thắng đã xóa (NotFound) thay vì ghi lên bản chụp cũ.
        row = await self._custom_words.get_by_id(
            custom_word_id, include_deleted=True, for_update=True
        )
        if row is None or row.user_id != user_id:
            raise NotFoundError(
                "Không có từ bổ sung này hoặc từ đã bị xóa.",
                reason="word_not_found",
            )
        if not row.is_deleted:
            return CustomWordResult(kind="updated", custom_word=row)
        # Q2 cache server (V10): Đ18 chỉ áp khi cặp đã trùng từ Kho
        # CÔNG KHAI — từ Kho nháp không ép thành link.
        kho = await self._words.get_by_pair(
            row.written_form, row.reading, only_public=True
        )
        if kho is not None:
            # Đ18: lúc này cặp đã trùng từ Kho → thành link ngay.
            # (A) Đ16 điểm 5: khôi phục là hành động của chính user nên
            # thành link RIÊNG (giữ dòng custom, đặt word_id), KHÔNG
            # chèn occurrence chung như _convert_custom_to_link. Dòng
            # đang xóa mềm phải khôi phục lại (is_deleted=false) sau
            # khi gắn link — _link_custom_to_kho không làm việc này.
            custom = await self._link_custom_to_kho(user_id, row, kho)
            await self._custom_words.restore(custom)
            return CustomWordResult(
                kind="linked", custom_word=custom, word=kho
            )
        row.edited_at = datetime.now(timezone.utc)
        await self._custom_words.restore(row)
        return CustomWordResult(kind="restored", custom_word=row)

    @atomic
    async def hard_delete_custom_word(
        self, *, user_id: UUID, custom_word_id: UUID
    ) -> None:
        # Race chuyển trạng thái: khóa dòng chính trước khi xóa
        # tiến độ + dòng — xóa hẳn hai lượt song song lượt thua
        # nhận NotFound như tuần tự thay vì cùng "thành công".
        row = await self._custom_words.get_by_id_with_includes(
            custom_word_id, "progress_rows", include_deleted=True,
            for_update=True,
        )
        if row is None or row.user_id != user_id:
            raise NotFoundError(
                "Không có từ bổ sung này hoặc từ đã bị xóa.",
                reason="word_not_found",
            )
        for progress_row in list(row.progress_rows or []):
            await self._progress.hard_delete(progress_row)
        await self._custom_words.hard_delete(row)

    # -- Admin sửa Kho trực tiếp (Đ15) ----------------------------------

    @atomic
    async def update_kho_word(
        self,
        *,
        word_id: UUID,
        written_form: str,
        reading: str,
        meaning: str | None = None,
        dictionary_form: str | None = None,
        dictionary_reading: str | None = None,
        part_of_speech: str | None = None,
        aliases: str | None = None,
        is_admin: bool = False,
    ) -> Word:
        return await self._integrity_race_safe(
            lambda: self._update_kho_word_once(
                word_id=word_id,
                written_form=written_form,
                reading=reading,
                meaning=meaning,
                dictionary_form=dictionary_form,
                dictionary_reading=dictionary_reading,
                part_of_speech=part_of_speech,
                aliases=aliases,
                is_admin=is_admin,
            )
        )

    async def _update_kho_word_once(
        self,
        *,
        word_id: UUID,
        written_form: str,
        reading: str,
        meaning: str | None = None,
        dictionary_form: str | None = None,
        dictionary_reading: str | None = None,
        part_of_speech: str | None = None,
        aliases: str | None = None,
        is_admin: bool = False,
    ) -> Word:
        if not is_admin:
            raise ForbiddenError("chỉ admin mới sửa được dữ liệu Kho")
        written_form = unicodedata.normalize("NFC", written_form.strip())
        reading = unicodedata.normalize("NFC", reading.strip())
        # Nghĩa NFC như cặp từ và đường tạo/sửa từ tự tạo.
        meaning = unicodedata.normalize(
            "NFC", (meaning or "").strip()
        ) or None
        _validate_word_pair(written_form, reading)
        _validate_meaning(meaning)
        from .word_links import PARTS_OF_SPEECH
        if part_of_speech is not None and \
                part_of_speech not in PARTS_OF_SPEECH:
            raise ValidationError("Loại từ không hợp lệ.")
        word = await self._words.get_by_id(word_id)
        if word is None:
            raise NotFoundError(
                "Không có từ Kho này.", reason="word_not_found"
            )
        others = [
            r
            for r in await self._words.list_by_written_form(
                written_form,
                offset=0,
                limit=500,
                include_deleted=True,
            )
            if r.id != word.id
        ]
        other = others[0] if others else None
        if other is not None:
            raise ValidationError(
                "Mặt chữ này đã có từ Kho khác"
                + (
                    " đang xóa mềm — hãy khôi phục bản cũ thay vì "
                    "sửa thành trùng."
                    if other.is_deleted
                    else "."
                ),
                reason="word_duplicate_kho",
            )
        # Audit đợt 7: sửa cùng bộ ba là no-op về edited_at/delta
        # churn; vẫn chạy convert-matching Đ18 (đường sửa chữa
        # custom trùng cặp mới xuất hiện), router chỉ bỏ qua tái
        # kiểm cache khi convert cũng không tạo occurrence nào.
        new_meta = {
            "dictionary_form": (
                dictionary_form if dictionary_form is not None
                else word.dictionary_form),
            "dictionary_reading": (
                dictionary_reading if dictionary_reading is not None
                else word.dictionary_reading),
            "part_of_speech": (
                part_of_speech if part_of_speech is not None
                else word.part_of_speech),
            "aliases": (
                aliases if aliases is not None else word.aliases),
        }
        unchanged = (
            word.written_form == written_form
            and word.reading == reading
            and word.meaning == meaning
            and all(getattr(word, k) == v for k, v in new_meta.items())
        )
        # Snapshot để thua race unique (uq_words_written_reading)
        # khôi phục object trước khi _integrity_race_safe chạy lại:
        # rollback DB không tự hoàn object trong bộ nhớ/fake, lần
        # hai phải kiểm trùng từ bản cũ thay vì tưởng đã sửa xong
        # (unchanged) rồi nuốt lỗi.
        snapshot = (
            word.written_form,
            word.reading,
            word.meaning,
            word.edited_at,
            word.dictionary_form,
            word.dictionary_reading,
            word.part_of_speech,
            word.aliases,
        )
        try:
            if not unchanged:
                word.written_form = written_form
                word.reading = reading
                word.meaning = meaning
                for _k, _v in new_meta.items():
                    setattr(word, _k, _v)
                now = datetime.now(timezone.utc)
                if word.edited_at is not None and now <= word.edited_at:
                    from datetime import timedelta

                    now = word.edited_at + timedelta(milliseconds=1)
                word.edited_at = now
                await self._words.update(word)
            # Đ18: cặp mới có thể trùng từ tự tạo đã có → thành
            # link ngay.
            from .word_links import sync_word_links
            await sync_word_links(self._session, word)
            converted = await self._convert_matching(word)
        except IntegrityError:
            (
                word.written_form,
                word.reading,
                word.meaning,
                word.edited_at,
                word.dictionary_form,
                word.dictionary_reading,
                word.part_of_speech,
                word.aliases,
            ) = snapshot
            raise
        word._kho_noop = unchanged and not converted
        return word

    # -- Xóa mềm / khôi phục / xóa hẳn từ gốc --------------------------

    @atomic
    async def soft_delete_word(
        self, *, word_id: UUID, is_admin: bool = False
    ) -> Word:
        if not is_admin:
            raise ForbiddenError("chỉ admin mới xóa được từ gốc")
        # Race chuyển trạng thái: khóa dòng trước khi kiểm/ghi —
        # bấm đúp xóa mềm lượt thua thấy dòng đã xóa mềm của
        # người thắng và nhận NotFound như đường tuần tự.
        word = await self._words.get_by_id(word_id, for_update=True)
        if word is None:
            raise NotFoundError(f"không có từ Kho {word_id}")
        # Đóng dấu edited_at để delta đồng bộ bắt được lần xóa (§1.1).
        word._kho_noop = False
        word.edited_at = datetime.now(timezone.utc)
        await self._words.delete(word)  # Đ22: xóa mềm, KHÔNG bầu cử.
        return word

    @atomic
    async def restore_word(
        self, *, word_id: UUID, is_admin: bool = False
    ) -> Word:
        # Race occurrence/trùng mặt chữ lúc khôi phục + convert
        # Đ18: thua race thử lại một lần như sửa Kho (16/12/2026).
        return await self._integrity_race_safe(
            lambda: self._restore_word_once(
                word_id=word_id, is_admin=is_admin
            )
        )

    async def _restore_word_once(
        self, *, word_id: UUID, is_admin: bool = False
    ) -> Word:
        if not is_admin:
            raise ForbiddenError("chỉ admin mới khôi phục được từ gốc")
        # Khóa dòng: khôi phục chạy đua xóa hẳn lượt thua thấy
        # dòng không còn tồn tại, nhận NotFound thay vì ghi lên
        # dòng người thắng đã xóa thành 500.
        word = await self._words.get_by_id(
            word_id, include_deleted=True, for_update=True)
        if word is None:
            raise NotFoundError(f"không có từ Kho {word_id}")
        # Ma trận quan hệ: khôi phục khi đã có bản HIỆN cùng
        # written_form thì chặn + chọn bản, không tạo hai bản hiện
        # trùng mặt chữ (trừ nhóm đa reading cũ đã hiện sẵn cả hai:
        # lúc đó word đang hiện, restore là no-op giữ nguyên).
        if not word.is_deleted:
            # Audit đợt 7: restore từ đang hiện là no-op thật như
            # comment ma trận quan hệ — không bump edited_at, không
            # tính lại bài gốc, không quét convert-matching.
            word._kho_noop = True
            return word
        word._kho_noop = False
        others = [
            r
            for r in await self._words.list_by_written_form(
                word.written_form, offset=0, limit=500
            )
            if r.id != word.id
        ]
        if others:
            raise ValidationError(
                "Mặt chữ này đã có từ Kho đang hiện — hãy gộp/"
                "xóa bản hiện trước khi khôi phục bản cũ.",
                reason="word_restore_conflict",
            )
        # Snapshot để thua race khôi phục object: rollback DB
        # không tự hoàn object trong bộ nhớ/fake, lần hai phải
        # chạy lại từ trạng thái xóa mềm thay vì tưởng restore
        # là no-op rồi bỏ convert.
        snapshot = (word.is_deleted, word.edited_at, word.lesson_id)
        try:
            word.edited_at = datetime.now(timezone.utc)
            await self._words.restore(word)  # Trở lại đúng như cũ (Đ22).
            # Khôi phục mới tính lại bài gốc theo occurrence sớm
            # nhất (occurrence giữ DB lúc xóa mềm; 13/12).
            await self._recompute_origin_lesson(word)
            await self._convert_matching(word)  # Đ18.
        except IntegrityError:
            (
                word.is_deleted,
                word.edited_at,
                word.lesson_id,
            ) = snapshot
            raise
        return word

    async def _all_pages(self, fetch) -> list:
        """Quét toàn bộ theo trang 500, KHÔNG giới hạn tổng số dòng
        (bỏ trần 500 cũ ở hard-delete: >500 state/link vẫn xử lý hết)."""
        rows: list = []
        offset = 0
        while True:
            batch = await fetch(offset, 500)
            if not batch:
                break
            rows.extend(batch)
            offset += len(batch)
            if len(batch) < 500:
                break
        return rows

    async def _hard_delete_impact(
        self, word: Word
    ) -> HardDeleteWordImpact:
        custom = await self._all_pages(
            lambda o, l: self._custom_words.list_by_word_id(
                word.id,
                offset=o,
                limit=l,
                include_deleted=True,
                include_inactive=True,
            )
        )
        # Audit đợt 7: đếm state trỏ tới từ bằng query thay quét
        # toàn bộ study_states của mọi user mỗi lần xem/xóa hẳn.
        state_refs, checkpoint_refs = (
            await self._study_states.count_word_refs(word.id)
        )
        progress = await self._all_pages(
            lambda o, l: self._progress.list_by_word(
                word.id, offset=o, limit=l
            )
        )
        occurrences = await self._all_pages(
            lambda o, l: self._occurrences.list_by_word(
                word.id,
                offset=o,
                limit=l,
                include_deleted_word=True,
            )
        )
        kanji = await self._all_pages(
            lambda o, l: self._word_kanji.list_by_word(
                word.id, offset=o, limit=l
            )
        )
        characters = await self._all_pages(
            lambda o, l: self._word_characters.list_by_word(
                word.id, offset=o, limit=l
            )
        )
        return HardDeleteWordImpact(
            word_id=word.id,
            written_form=word.written_form,
            custom_links=len(custom),
            study_states=state_refs,
            checkpoint_states=checkpoint_refs,
            word_kanji=len(kanji),
            word_characters=len(characters),
            occurrences=len(occurrences),
            progress_rows=len(progress),
            progress_users=len({r.user_id for r in progress}),
        )

    def _require_progress_confirmation(
        self, impact: HardDeleteWordImpact, confirmed: bool
    ) -> None:
        if impact.progress_rows and not confirmed:
            raise ValidationError(
                "Xóa hẳn sẽ mất thật "
                f"{impact.progress_rows} dòng tiến độ của "
                f"{impact.progress_users} người học (kèm "
                f"{impact.occurrences} occurrence, "
                f"{impact.custom_links} link từ tự tạo sẽ được gỡ "
                "link giữ dòng). Hãy xác nhận phá hủy tiến độ riêng "
                "rồi gọi lại.",
                reason="hard_delete_progress_confirm_required",
            )

    async def preview_hard_delete_word(
        self, *, word_id: UUID, is_admin: bool = False
    ) -> HardDeleteWordImpact:
        if not is_admin:
            raise ForbiddenError("chỉ admin mới xem được ảnh hưởng xóa hẳn")
        word = await self._words.get_by_id(word_id, include_deleted=True)
        if word is None:
            raise NotFoundError(f"không có từ Kho {word_id}")
        return await self._hard_delete_impact(word)

    @atomic
    async def remove_origin_occurrence(
        self,
        *,
        word_id: UUID,
        is_admin: bool = False,
        confirm_progress_destruction: bool = False,
    ) -> ElectionResult:
        if not is_admin:
            raise ForbiddenError("chỉ admin / pipeline mới gỡ từ gốc")
        word = await self._words.get_by_id(word_id)
        if word is None:
            raise NotFoundError(f"không có từ Kho {word_id}")
        origin = None
        remaining: list[WordOccurrence] = []
        for occ in await self._all_pages(
            lambda o, l: self._occurrences.list_by_word(
                word_id, offset=o, limit=l
            )
        ):
            if occ.lesson_id == word.lesson_id and origin is None:
                origin = occ
            else:
                remaining.append(occ)
        if origin is None:
            raise NotFoundError(
                f"từ {word_id} không còn occurrence gốc để gỡ"
            )
        if not remaining:
            # Hết link -> hard-delete: kiểm xác nhận progress TRƯỚC
            # khi xóa bất cứ dòng nào (kể cả occurrence gốc).
            impact = await self._hard_delete_impact(word)
            self._require_progress_confirmation(
                impact, confirm_progress_destruction
            )
        await self._occurrences.hard_delete(origin)
        if not remaining:
            await self._hard_delete_word_rows(word)
            return ElectionResult(
                kind="deleted",
                word_id=word.id,
                deleted_occurrence_id=origin.id,
            )
        new_lesson_id = await self._earliest_lesson_id(remaining)
        word.lesson_id = new_lesson_id
        word.edited_at = datetime.now(timezone.utc)
        await self._words.update(word)
        return ElectionResult(
            kind="elected",
            word_id=word.id,
            new_lesson_id=new_lesson_id,
            word=word,
            deleted_occurrence_id=origin.id,
        )

    @atomic
    async def delete_word_from_kho(
        self,
        *,
        word_id: UUID,
        is_admin: bool = False,
        confirm_progress_destruction: bool = False,
    ) -> HardDeleteWordImpact:
        if not is_admin:
            raise ForbiddenError("chỉ admin mới xóa hẳn từ khỏi Kho")
        # Khóa dòng trước khi tính impact + xóa: hai lượt xóa hẳn
        # song song lượt thua nhận NotFound như đường tuần tự,
        # không tính impact/audit hai lần.
        word = await self._words.get_by_id(
            word_id, include_deleted=True, for_update=True)
        if word is None:
            raise NotFoundError(f"không có từ Kho {word_id}")
        impact = await self._hard_delete_impact(word)
        self._require_progress_confirmation(
            impact, confirm_progress_destruction
        )
        await self._hard_delete_word_rows(word)
        return impact

    # -- Đ18: chuyển trùng tiềm ẩn thành link --------------------------

    @atomic
    async def convert_custom_words_matching_kho_word(
        self, *, word_id: UUID, is_admin: bool = False
    ) -> list[CustomWordResult]:
        # Race occurrence lúc convert Đ18: thua race thử lại một
        # lần, lần hai thấy occurrence người thắng (16/12/2026).
        async def _convert():
            if not is_admin:
                raise ForbiddenError(
                    "chỉ admin / pipeline mới chạy Đ18"
                )
            word = await self._words.get_by_id(word_id)
            if word is None:
                raise NotFoundError(f"không có từ Kho {word_id}")
            return await self._convert_matching(word)

        return await self._integrity_race_safe(_convert)

    # -- Hàm phụ ---------------------------------------------------------

    async def _load_own_custom_word(
        self, user_id: UUID, custom_word_id: UUID
    ) -> CustomWord:
        # Race chuyển trạng thái: khóa dòng trước khi kiểm/ghi —
        # sửa/xóa mềm chạy đua nhau lượt thua kiểm trên trạng thái
        # người thắng đã commit thay vì bản chụp cũ.
        row = await self._custom_words.get_by_id(
            custom_word_id, for_update=True)
        if row is None:
            raise NotFoundError(
                "Không có từ bổ sung này hoặc từ đã bị xóa.",
                reason="word_not_found",
            )
        if row.user_id != user_id:
            raise ForbiddenError(
                "Từ bổ sung này không phải của bạn.",
                reason="word_not_owner",
            )
        return row

    async def _merge_progress_on_link(
        self, user_id: UUID, custom: CustomWord, kho_word: Word
    ) -> None:
        """Gộp tiến độ Đ4-a: Kho giữ tiến độ của nó nếu đã có; chỉ khi
        Kho chưa có dòng thì lấy nguyên dòng của từ tự tạo."""
        kho_progress = await self._progress.get_by_user_word(
            user_id, kho_word.id
        )
        custom_progress = await self._progress.get_by_user_custom_word(
            user_id, custom.id
        )
        if kho_progress is not None:
            if custom_progress is not None:
                await self._progress.hard_delete(custom_progress)
        elif custom_progress is not None:
            custom_progress.word_id = kho_word.id
            custom_progress.custom_word_id = None
            await self._progress.update(custom_progress)

    async def _merge_progress_custom_to_custom(
        self, user_id: UUID, source: CustomWord, target: CustomWord
    ) -> None:
        """Gộp tiến độ Đ4-a, custom→custom (điểm 3 Đ16): từ đích giữ
        tiến độ của nó nếu đã có; chỉ khi từ đích chưa có dòng thì lấy
        nguyên dòng của từ nguồn (đổi khóa sang từ đích)."""
        target_progress = await self._progress.get_by_user_custom_word(
            user_id, target.id
        )
        source_progress = await self._progress.get_by_user_custom_word(
            user_id, source.id
        )
        if target_progress is not None:
            if source_progress is not None:
                await self._progress.hard_delete(source_progress)
        elif source_progress is not None:
            source_progress.custom_word_id = target.id
            await self._progress.update(source_progress)

    async def _repoint_study_states(
        self, user_id: UUID, old_custom_id: UUID, new_word_id: UUID
    ) -> None:
        """Trỏ lại vị trí/checkpoint từ id tự tạo cũ sang id đích —
        id từ Kho (§5.2 (b)) hoặc id từ tự tạo khác (Đ16 điểm 3).
        Chỉ quét trạng thái của chính user đó."""
        states = await self._study_states.list_by_user(
            user_id, offset=0, limit=500
        )
        for state in states:
            changed = False
            if state.current_word_id == old_custom_id:
                state.current_word_id = new_word_id
                changed = True
            checkpoint = state.checkpoint
            if (
                isinstance(checkpoint, dict)
                and checkpoint.get("id") is not None
                and str(checkpoint.get("id")) == str(old_custom_id)
            ):
                checkpoint = dict(checkpoint)
                checkpoint["id"] = str(new_word_id)
                state.checkpoint = checkpoint
                changed = True
            if changed:
                await self._study_states.update(state)

    async def _ensure_occurrence(
        self, lesson_id: UUID, kho_word: Word
    ) -> WordOccurrence:
        """Occurrence chung (lesson, word) — có rồi thì lấy lại,
        chưa có thì chèn đóng dấu now() để delta/version nhích."""
        occ = await self._occurrences.get_by_lesson_and_word(
            lesson_id, kho_word.id
        )
        if occ is None:
            occ = await self._occurrences.add(
                WordOccurrence(
                    lesson_id=lesson_id,
                    word_id=kho_word.id,
                    edited_at=datetime.now(timezone.utc),
                )
            )
        return occ

    async def _ensure_persistent_link_row(
        self,
        *,
        user_id: UUID,
        lesson_id: UUID,
        written_form: str,
        reading: str,
        meaning: str | None,
        kho: Word,
        target: CustomWord | None,
    ) -> CustomWord:
        """Dòng link bền của người thêm trong /add-words.

        Mọi link tạo từ luồng Bổ sung từ đều có dòng custom
        `word_id` của chính người thêm (kể cả link cùng bài a1 và
        link chung Admin): GET /custom-words lúc reload dựng lại
        dòng link từ đây; xóa link = xóa mềm dòng này (Đ23), thêm
        lại khôi phục đúng dòng cũ, không bản sao. Từ Kho,
        occurrence và tiến độ không đổi ngoài gộp Đ4-a khi có từ
        tự tạo cũ. Bài của dòng cũ giữ nguyên; dòng mới/khôi phục
        gắn bài đang thêm."""
        if target is not None:
            target.written_form = written_form
            target.reading = reading
            target.meaning = meaning
            return await self._link_custom_to_kho(user_id, target, kho)
        deleted = await self._custom_words.get_by_user_pair(
            user_id, written_form, reading, include_deleted=True
        )
        if deleted is not None and deleted.is_deleted:
            deleted.lesson_id = lesson_id
            deleted.word_id = kho.id
            deleted.meaning = meaning
            deleted.edited_at = datetime.now(timezone.utc)
            await self._custom_words.restore(deleted)
            await self._merge_progress_on_link(user_id, deleted, kho)
            await self._repoint_study_states(user_id, deleted.id, kho.id)
            return deleted
        row = CustomWord(
            user_id=user_id,
            lesson_id=lesson_id,
            written_form=written_form,
            reading=reading,
            meaning=meaning,
            word_id=kho.id,
        )
        return await self._custom_words.add(row)

    async def _link_custom_to_kho(
        self, user_id: UUID, custom: CustomWord, kho_word: Word
    ) -> CustomWord:
        """(A) Đ16 điểm 5: từ tự tạo của user thành link RIÊNG tới từ
        Kho — giữ dòng custom, đặt word_id trỏ từ Kho, KHÔNG chèn
        occurrence, KHÔNG xóa dòng custom. Gộp tiến độ Đ4-a, trỏ lại
        vị trí sang id từ Kho. Cặp (written_form/reading) + nghĩa
        riêng của user GIỮ NGUYÊN trên dòng (hiển thị thì FE hiện
        nghĩa Kho theo Đ17, tra từ cache theo word_id)."""
        custom.word_id = kho_word.id
        custom.edited_at = datetime.now(timezone.utc)
        await self._custom_words.update(custom)
        await self._merge_progress_on_link(user_id, custom, kho_word)
        await self._repoint_study_states(user_id, custom.id, kho_word.id)
        return custom

    async def _convert_custom_to_link(
        self, user_id: UUID, custom: CustomWord, kho_word: Word
    ) -> WordOccurrence:
        """Một từ tự tạo thành link tới từ Kho: thêm occurrence (nếu
        chưa có), gộp tiến độ Đ4-a, trỏ lại vị trí, xóa dòng custom.
        Nghĩa tự tạo BỎ (Đ17) — link hiện nghĩa từ gốc."""
        occ = await self._occurrences.get_by_lesson_and_word(
            custom.lesson_id, kho_word.id
        )
        if occ is None:
            # Cache-delta V5: occurrence mới đóng dấu now() để version
            # nhóm occurrences nhích.
            occ = await self._occurrences.add(
                WordOccurrence(
                    lesson_id=custom.lesson_id,
                    word_id=kho_word.id,
                    edited_at=datetime.now(timezone.utc),
                )
            )
        # Occurrence mới ở bài custom có thể sớm hơn bài gốc hiện
        # tại → tính lại bài gốc (13/12).
        await self._recompute_origin_lesson(kho_word)
        await self._merge_progress_on_link(user_id, custom, kho_word)
        await self._repoint_study_states(user_id, custom.id, kho_word.id)
        await self._custom_words.hard_delete(custom)
        return occ

    async def _convert_matching(
        self, kho_word: Word
    ) -> list[CustomWordResult]:
        """Chuyển mọi từ tự tạo trùng cặp với từ Kho thành link.
        Thu thập đủ danh sách trước rồi mới đổi (tránh lệch phân trang
        khi xóa dòng giữa chừng). Audit đợt 7: query theo cặp thay
        quét toàn bộ custom_words của mọi user mỗi lần sửa/khôi
        phục/convert từ Kho."""
        matches: list[CustomWord] = []
        offset = 0
        while True:
            page = await self._custom_words.list_by_pair(
                kho_word.written_form,
                kho_word.reading,
                offset=offset,
                limit=500,
            )
            if not page:
                break
            matches.extend(page)
            offset += len(page)
            if len(page) < 500:
                break
        results: list[CustomWordResult] = []
        for custom in matches:
            occ = await self._convert_custom_to_link(
                custom.user_id, custom, kho_word
            )
            results.append(
                CustomWordResult(kind="linked", word=kho_word, occurrence=occ)
            )
        return results

    async def _recompute_origin_lesson(self, word: Word) -> bool:
        """Bài gốc = occurrence sớm nhất (Chủ tịch duyệt 13/12).

        Gọi sau mọi đường tạo occurrence chung (Admin link, convert
        custom→link, restore). Chỉ đổi `lesson_id` + `edited_at`
        khi lệch — word ID/progress/custom/state giữ nguyên, delta
        bắt qua edited_at, cache write-through qua router/revalidate.
        Từ xóa mềm không tính lại (không khôi phục ngầm); không
        occurrence thì giữ nguyên. Trả True nếu đã đổi."""
        if word.is_deleted:
            return False
        occurrences = await self._all_pages(
            lambda o, l: self._occurrences.list_by_word(
                word.id,
                offset=o,
                limit=l,
                include_deleted_word=True,
            )
        )
        if not occurrences:
            return False
        earliest = await self._earliest_lesson_id(occurrences)
        if earliest == word.lesson_id:
            return False
        word.lesson_id = earliest
        now = datetime.now(timezone.utc)
        if word.edited_at is not None and now <= word.edited_at:
            from datetime import timedelta

            now = word.edited_at + timedelta(milliseconds=1)
        word.edited_at = now
        await self._words.update(word)
        return True

    async def _earliest_lesson_id(
        self, occurrences: list[WordOccurrence]
    ) -> UUID:
        """Link sớm nhất theo L2: khóa → số bài → Katsudoo trước Rikai."""
        best: tuple[tuple[int, int, str], int, int, UUID] | None = None
        for occ in occurrences:
            lesson = await self._lessons.get_by_id(occ.lesson_id)
            if lesson is None:
                continue
            course = await self._courses.get_by_id(lesson.course_id)
            if course is None:
                continue
            key = lesson_order_key(
                course.code,
                lesson.lesson_number,
                lesson.book_type,
                lesson.id,
            )
            if best is None or key < best:
                best = key
        if best is None:
            raise NotFoundError("không còn link nào có bài hợp lệ")
        return best[3]

    async def _hard_delete_word_rows(self, word: Word) -> None:
        """Xóa hẳn từ Kho theo ma trận quan hệ (13/12): đếm/unlink
        tường minh mọi quan hệ, quét trang không trần 500.

        - custom link (kể cả custom đã xóa mềm): UNLINK word_id=NULL,
          giữ dòng custom + nghĩa riêng + progress custom — FK
          NO ACTION không còn chặn/500, user không mất từ tự tạo.
        - study state: gỡ current_word_id + checkpoint["id"] ở MỌI
          state (kể cả checkpoint trỏ từ mà current trỏ từ khác).
        - word_kanji: xóa tay từng link theo trang.
        - occurrence/progress/word_characters: cascade delete-orphan
          trên Word (progress đã được xác nhận phá hủy riêng ở
          đường gọi khi còn dòng).
        - tombstone RAM ghi sau khi DB xóa thành công (Q3)."""
        now = datetime.now(timezone.utc)
        # Unlink custom: mỗi vòng lấy trang đầu vì word_id vừa NULL
        # nên dòng rời khỏi tập lọc — hết trang rỗng là xong, không
        # trần tổng số.
        while True:
            batch = await self._custom_words.list_by_word_id(
                word.id,
                offset=0,
                limit=500,
                include_deleted=True,
                include_inactive=True,
            )
            if not batch:
                break
            for custom in batch:
                custom.word_id = None
                custom.edited_at = now
                await self._custom_words.update(custom)
        # State: quét toàn bộ theo trang (checkpoint JSON không FK
        # nên không lọc theo current_word_id được).
        wid = str(word.id)
        for state in await self._all_pages(
            lambda o, l: self._study_states.list(offset=o, limit=l)
        ):
            changed = False
            if state.current_word_id == word.id:
                state.current_word_id = None
                changed = True
            if (
                isinstance(state.checkpoint, dict)
                and str(state.checkpoint.get("id")) == wid
            ):
                state.checkpoint = {
                    key: value
                    for key, value in state.checkpoint.items()
                    if key != "id"
                }
                changed = True
            if changed:
                await self._study_states.update(state)
        while True:
            batch = await self._word_kanji.list_by_word(
                word.id, offset=0, limit=500
            )
            if not batch:
                break
            for link in batch:
                await self._word_kanji.hard_delete(link)
        await self._words.hard_delete(word)
        record_hard_deleted(word.id)
