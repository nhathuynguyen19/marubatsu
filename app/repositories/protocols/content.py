"""Protocol nhóm nội dung dùng chung — Database v2 §3.1.

Bảng: courses, lessons, words, word_occurrences, grammar_points,
written_characters, kanji, grammar_foundations. Nội dung Kho chỉ
đọc với user, chỉ pipeline (cào Minato) ghi.
"""

from datetime import datetime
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
from .common import EntityRepository


class CourseRepository(EntityRepository[Course]):
    """Khóa học (vd A1, A2-3) — ``code`` UNIQUE."""

    async def get_by_code(
        self,
        code: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> Course | None:
        """Tìm khóa theo mã (vd 'A1', 'A2-3').

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``)."""
        ...

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        """(timestamp thay đổi mới nhất, số dòng visible) — COUNT +
        MAX tổng hợp cho GET /sync/version (cache-delta, V5:
        MAX(edited_at)); MAX tính trên mọi dòng kể cả đã xóa mềm
        (xóa mềm đã đóng dấu `edited_at` nên phải làm version
        nhích); COUNT chỉ đếm dòng visible. None khi chưa có
        timestamp nào. Q2 cache server (V10): ``only_public=True`` thì
        MAX + COUNT chỉ tính trên dòng công khai."""
        ...


class LessonRepository(EntityRepository[Lesson]):
    """Bài học trong khóa — UNIQUE(course_id, name)."""

    async def list_by_course(
        self,
        course_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[Lesson]:
        """Mọi bài của một khóa (sắp theo khóa chính).

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``)."""
        ...

    async def get_by_course_and_name(
        self,
        course_id: UUID,
        name: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> Lesson | None:
        """Tìm bài theo (khóa, tên bài) — cặp UNIQUE."""
        ...

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        """(timestamp thay đổi mới nhất, số dòng visible) — COUNT +
        MAX tổng hợp cho GET /sync/version (cache-delta, V5:
        MAX(edited_at)); MAX tính trên mọi dòng kể cả đã xóa mềm
        (xóa mềm đã đóng dấu `edited_at` nên phải làm version
        nhích); COUNT chỉ đếm dòng visible. None khi chưa có
        timestamp nào. Q2 cache server (V10): ``only_public=True`` thì
        MAX + COUNT chỉ tính trên dòng công khai."""
        ...


class WordRepository(EntityRepository[Word]):
    """Từ chính — lưu 1 lần ở lần xuất hiện đầu tiên.

    Định danh từ là cặp (written_form, reading) — UNIQUE theo cặp
    đó, meaning KHÔNG nằm trong định danh (Q7 đã chốt).
    """

    async def get_by_pair(
        self,
        written_form: str,
        reading: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> Word | None:
        """Tìm từ Kho theo cặp (mặt chữ, cách đọc).

        Q2 cache server (V10): ``only_public=True`` thì chỉ khớp dòng
        Kho công khai (``is_public = true``) — dòng nháp không tính
        là trùng Kho."""
        ...

    async def list_by_written_form(
        self,
        written_form: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[Word]:
        """Mọi từ Kho cùng written_form (luật trùng chỉ theo mặt chữ,
        gồm bản xóa mềm khi include_deleted) — có thể >1 dòng ở dữ
        liệu cũ đa reading, bên gọi không được giả định duy nhất."""
        ...

    async def list_by_lesson(
        self,
        lesson_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[Word]:
        """Từ có lần xuất hiện ĐẦU TIÊN ở bài này (lesson_id của từ).

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``)."""
        ...

    async def list_by_ids(
        self,
        ids: list[UUID],
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[Word]:
        """Nhiều từ theo danh sách id — 1 query batch (tránh N+1 khi
        gộp từ liên kết trong `list_words_in_lesson`). Thứ tự trả về
        không đảm bảo; bên gọi tự sắp lại theo thứ tự cần."""
        ...

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        """(timestamp thay đổi mới nhất, số dòng visible) — COUNT +
        MAX tổng hợp cho GET /sync/version (cache-delta:
        MAX(COALESCE(edited_at, created_at))); MAX tính trên mọi
        dòng kể cả đã xóa mềm (xóa mềm đã đóng dấu `edited_at`
        nên phải làm version nhích); COUNT chỉ đếm dòng visible.
        None khi chưa có timestamp nào. Q2 cache server (V10): ``only_public=True`` thì
        MAX + COUNT chỉ tính trên dòng công khai."""
        ...


class WordOccurrenceRepository(EntityRepository[WordOccurrence]):
    """Lần xuất hiện (từ liên kết) — KHÔNG có cột position, KHÔNG cờ.

    Gỡ lần xuất hiện là xóa vật lý dòng; lập lại được từ dữ liệu gốc.
    Occurrence của từ đã xóa mềm giữ trong DB nhưng loại khỏi đọc
    hiện hành/counts/delta (``include_deleted_word=True`` mới lấy).
    """

    async def get_by_lesson_and_word(
        self, lesson_id: UUID, word_id: UUID
    ) -> WordOccurrence | None:
        """Lần xuất hiện của một từ trong một bài
        (UNIQUE(lesson_id, word_id))."""
        ...

    async def list_by_lesson(
        self,
        lesson_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        only_public: bool = False,
        include_deleted_word: bool = False,
    ) -> list[WordOccurrence]:
        """Mọi lần xuất hiện trong một bài (từ nào xuất hiện ở bài này).

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``)."""
        ...

    async def list_by_word(
        self,
        word_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        only_public: bool = False,
        include_deleted_word: bool = False,
    ) -> list[WordOccurrence]:
        """Mọi lần xuất hiện của một từ (từ này ở những bài nào).

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``)."""
        ...

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        """(timestamp thay đổi mới nhất, số dòng) — COUNT + MAX tổng
        hợp cho GET /sync/version (cache-delta, V5: MAX(edited_at));
        count chỉ tính occurrence của từ đang hiện;
        None khi chưa có timestamp nào. Q2 cache server (V10): ``only_public=True`` thì
        MAX + COUNT chỉ tính trên dòng công khai."""
        ...


class GrammarPointRepository(EntityRepository[GrammarPoint]):
    """Điểm ngữ pháp — id VARCHAR dạng g-uuid, KHÔNG phải UUID."""

    async def lock_create(self, lesson_id: UUID) -> None:
        """Khóa tạo theo bài trong transaction: dedupe trùng hệt
        (audit đợt 7) phải quét sau khi lượt song song trước commit,
        không thì hai lượt cùng nội dung tạo hai dòng trùng."""
        ...

    async def list_by_lesson(
        self,
        lesson_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[GrammarPoint]:
        """Mọi điểm ngữ pháp của một bài.

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``)."""
        ...

    async def list_by_course(
        self,
        course_id: UUID | None = None,
        *,
        lesson_id: UUID | None = None,
        query: str | None = None,
        tag: str | None = None,
        offset: int = 0,
        limit: int = 100,
        only_public: bool = False,
    ) -> list[GrammarPoint]:
        """Lọc ngữ pháp khóa/bài/nhãn + tìm mẫu/nghĩa/công thức/
        từ khóa/ví dụ (V28)."""
        ...

    async def replace_grammar_extras(
        self, point: GrammarPoint, **extras
    ) -> None:
        """Thay ví dụ/nhãn/liên quan/Kiến thức nền/nguồn (V28);
        khóa nào không truyền thì giữ nguyên."""
        ...

    async def list_by_canonical(
        self,
        canonical_point_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[GrammarPoint]:
        """Các điểm ngữ pháp quy về cùng một điểm chuẩn
        (canonical_point_id)."""
        ...

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        """(timestamp thay đổi mới nhất, số dòng visible) — COUNT +
        MAX tổng hợp cho GET /sync/version (cache-delta, V5:
        MAX(edited_at)); MAX tính trên mọi dòng kể cả đã xóa mềm
        (xóa mềm đã đóng dấu `edited_at` nên phải làm version
        nhích); COUNT chỉ đếm dòng visible. None khi chưa có
        timestamp nào. Q2 cache server (V10): ``only_public=True`` thì
        MAX + COUNT chỉ tính trên dòng công khai."""
        ...


class WrittenCharacterRepository(EntityRepository[WrittenCharacter]):
    """Ký tự viết (kanji / hiragana / katakana) — chỉ có is_deleted,
    KHÔNG có is_activated."""

    async def get_by_character(
        self,
        character: str,
        *,
        include_deleted: bool = False,
        only_public: bool = False,
    ) -> WrittenCharacter | None:
        """Tìm ký tự theo mặt chữ (UNIQUE).

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``)."""
        ...

    async def list_by_type(
        self,
        character_type: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        only_public: bool = False,
    ) -> list[WrittenCharacter]:
        """Ký tự theo loại ('kanji' | 'hiragana' | 'katakana').

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``)."""
        ...

    async def list_by_lesson(
        self,
        lesson_id: UUID,
        *,
        include_deleted: bool = False,
        only_public: bool = False,
    ) -> list[WrittenCharacter]:
        """Ký tự viết (kèm stroke_data) của MỘT bài — mỗi ký tự chỉ
        1 lần dù dùng chung ở nhiều từ trong bài (tải hết 1 lần khi
        chọn bài, anh dặn 10/12 15:53). Trả theo mặt chữ để thứ tự
        ổn định cho cache client."""
        ...

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        """(timestamp thay đổi mới nhất, số dòng visible) — COUNT +
        MAX tổng hợp cho GET /sync/version (cache-delta, V5:
        MAX(edited_at)); MAX tính trên mọi dòng kể cả đã xóa mềm
        (xóa mềm đã đóng dấu `edited_at` nên phải làm version
        nhích); COUNT chỉ đếm dòng visible. None khi chưa có
        timestamp nào. Q2 cache server (V10): ``only_public=True`` thì
        MAX + COUNT chỉ tính trên dòng công khai. V12 cache server
        (khuyến nghị (ii), anh chọn 11/12 07:07): thêm `edited_at`
        cho written_characters để tính version timestamp-max như các
        nhóm khác."""
        ...


class KanjiRepository(EntityRepository[Kanji]):
    """Bảng tương lai — chưa có dữ liệu; chỉ có is_deleted."""

    async def get_by_character(
        self,
        character: str,
        *,
        include_deleted: bool = False,
    ) -> Kanji | None:
        """Tìm chữ kanji theo mặt chữ (UNIQUE)."""
        ...

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        """(timestamp thay đổi mới nhất, số dòng visible) — COUNT +
        MAX tổng hợp cho GET /sync/version (cache-delta, V5:
        MAX(edited_at)); MAX tính trên mọi dòng kể cả đã xóa mềm
        (xóa mềm đã đóng dấu `edited_at` nên phải làm version
        nhích); COUNT chỉ đếm dòng visible. None khi chưa có
        timestamp nào. Q2 cache server (V10): ``only_public=True`` thì
        MAX + COUNT chỉ tính trên dòng công khai. V11 cache server
        (Q8): thêm `edited_at` cho kanji để tính version
        timestamp-max như các nhóm khác."""
        ...


class GrammarFoundationRepository(EntityRepository[GrammarFoundation]):
    """Bảng tương lai — kiến thức nền tảng; chỉ có is_deleted."""

    async def lock_create(self, key: str) -> None:
        """Khóa tạo theo slug/chủ đề trong transaction: dedupe
        trùng hệt (audit đợt 7) phải quét sau khi lượt song song
        trước commit; không slug thì không unique nào chốt."""
        ...

    async def list_by_topic(
        self,
        topic: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
    ) -> list[GrammarFoundation]:
        """Kiến thức nền theo chủ đề (vd 'nhóm động từ')."""
        ...

    async def get_by_slug(
        self, slug: str
    ) -> GrammarFoundation | None:
        """Kiến thức nền theo slug (unique index, kể cả đã xóa mềm
        — kiểm trùng slug không quét toàn bảng, audit đợt 7)."""
        ...

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        """(timestamp thay đổi mới nhất, số dòng visible) — COUNT +
        MAX tổng hợp cho GET /sync/version (cache-delta, V5:
        MAX(edited_at)); MAX tính trên mọi dòng kể cả đã xóa mềm
        (xóa mềm đã đóng dấu `edited_at` nên phải làm version
        nhích); COUNT chỉ đếm dòng visible. None khi chưa có
        timestamp nào. Q2 cache server (V10): ``only_public=True`` thì
        MAX + COUNT chỉ tính trên dòng công khai. V11 cache server
        (Q8): thêm `edited_at` cho grammar_foundations để tính
        version timestamp-max như các nhóm khác."""
        ...


__all__ = [
    "CourseRepository",
    "GrammarFoundationRepository",
    "GrammarPointRepository",
    "KanjiRepository",
    "LessonRepository",
    "WordOccurrenceRepository",
    "WordRepository",
    "WrittenCharacterRepository",
]
