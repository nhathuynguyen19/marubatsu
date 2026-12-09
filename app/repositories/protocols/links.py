"""Protocol 4 bảng nối (quan hệ n–n) — Database v2 §3.4.

Bảng: lesson_kanji, word_kanji, word_characters,
foundation_grammar_points. Các bảng nối KHÔNG có is_deleted /
is_activated — gỡ liên kết là xóa vật lý dòng, lập lại được từ
dữ liệu gốc. Khóa chính đều là tổ hợp.
"""

from uuid import UUID

from app.models import (
    FoundationGrammarPoint,
    LessonKanji,
    WordCharacter,
    WordKanji,
)
from .common import EntityRepository


class LessonKanjiRepository(EntityRepository[LessonKanji]):
    """Chữ kanji trong một bài — suy ra, chỉ lập khi làm kanji."""

    async def get(
        self, lesson_id: UUID, kanji_id: UUID
    ) -> LessonKanji | None:
        """Một dòng nối theo khóa tổ hợp (lesson_id, kanji_id)."""
        ...

    async def list_by_lesson(
        self, lesson_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[LessonKanji]:
        """Mọi chữ kanji của một bài."""
        ...

    async def list_by_kanji(
        self, kanji_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[LessonKanji]:
        """Mọi bài có chứa một chữ kanji."""
        ...


class WordKanjiRepository(EntityRepository[WordKanji]):
    """Chữ kanji trong mặt chữ của một từ — suy ra."""

    async def get(
        self, word_id: UUID, kanji_id: UUID
    ) -> WordKanji | None:
        """Một dòng nối theo khóa tổ hợp (word_id, kanji_id)."""
        ...

    async def list_by_word(
        self, word_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordKanji]:
        """Mọi chữ kanji trong mặt chữ của một từ."""
        ...

    async def list_by_kanji(
        self, kanji_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordKanji]:
        """Mọi từ có chứa một chữ kanji."""
        ...


class WordCharacterRepository(EntityRepository[WordCharacter]):
    """Ký tự của từ — cần cho chế độ viết.

    Khóa tổ hợp (word_id, character_id, position_in_word).
    """

    async def get(
        self, word_id: UUID, character_id: UUID, position_in_word: int
    ) -> WordCharacter | None:
        """Một dòng nối theo khóa tổ hợp."""
        ...

    async def list_by_word(
        self, word_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordCharacter]:
        """Ký tự của một từ, theo đúng thứ tự vị trí trong từ
        (position_in_word tăng dần)."""
        ...

    async def list_by_character(
        self, character_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordCharacter]:
        """Mọi từ có chứa một ký tự."""
        ...


class FoundationGrammarPointRepository(
    EntityRepository[FoundationGrammarPoint]
):
    """TƯƠNG LAI — GrammarFoundation làm nền cho điểm ngữ pháp."""

    async def get(
        self, foundation_id: UUID, grammar_point_id: str
    ) -> FoundationGrammarPoint | None:
        """Một dòng nối theo khóa tổ hợp
        (foundation_id, grammar_point_id)."""
        ...

    async def list_by_foundation(
        self, foundation_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[FoundationGrammarPoint]:
        """Mọi điểm ngữ pháp dùng một kiến thức nền."""
        ...

    async def list_by_grammar_point(
        self, grammar_point_id: str, *, offset: int = 0, limit: int = 100
    ) -> list[FoundationGrammarPoint]:
        """Mọi kiến thức nền của một điểm ngữ pháp."""
        ...


__all__ = [
    "FoundationGrammarPointRepository",
    "LessonKanjiRepository",
    "WordCharacterRepository",
    "WordKanjiRepository",
]
