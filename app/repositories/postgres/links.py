"""Bản cài đặt Postgres 4 bảng nối — Database v2 §3.4.

Không có cờ: gỡ liên kết là xóa vật lý dòng (``delete`` của lớp
chung đã xử lý đúng — bảng nối không có cột cờ nên xóa thật).
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    FoundationGrammarPoint,
    LessonKanji,
    WordCharacter,
    WordKanji,
)
from app.repositories.protocols.links import (
    FoundationGrammarPointRepository,
    LessonKanjiRepository,
    WordCharacterRepository,
    WordKanjiRepository,
)
from .common import PostgresEntityRepository


class PostgresLessonKanjiRepository(
    PostgresEntityRepository[LessonKanji], LessonKanjiRepository
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, LessonKanji)

    async def get(
        self, lesson_id: UUID, kanji_id: UUID
    ) -> LessonKanji | None:
        return await self.get_by_id((lesson_id, kanji_id))

    async def list_by_lesson(
        self, lesson_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[LessonKanji]:
        stmt = (
            select(LessonKanji)
            .where(LessonKanji.lesson_id == lesson_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_kanji(
        self, kanji_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[LessonKanji]:
        stmt = (
            select(LessonKanji)
            .where(LessonKanji.kanji_id == kanji_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())


class PostgresWordKanjiRepository(
    PostgresEntityRepository[WordKanji], WordKanjiRepository
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, WordKanji)

    async def get(
        self, word_id: UUID, kanji_id: UUID
    ) -> WordKanji | None:
        return await self.get_by_id((word_id, kanji_id))

    async def list_by_word(
        self, word_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordKanji]:
        stmt = (
            select(WordKanji)
            .where(WordKanji.word_id == word_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_kanji(
        self, kanji_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordKanji]:
        stmt = (
            select(WordKanji)
            .where(WordKanji.kanji_id == kanji_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())


class PostgresWordCharacterRepository(
    PostgresEntityRepository[WordCharacter], WordCharacterRepository
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, WordCharacter)

    async def get(
        self, word_id: UUID, character_id: UUID, position_in_word: int
    ) -> WordCharacter | None:
        return await self.get_by_id(
            (word_id, character_id, position_in_word)
        )

    async def list_by_word(
        self, word_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordCharacter]:
        stmt = (
            select(WordCharacter)
            .where(WordCharacter.word_id == word_id)
            .order_by(WordCharacter.position_in_word)
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_character(
        self, character_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[WordCharacter]:
        stmt = (
            select(WordCharacter)
            .where(WordCharacter.character_id == character_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())


class PostgresFoundationGrammarPointRepository(
    PostgresEntityRepository[FoundationGrammarPoint],
    FoundationGrammarPointRepository,
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, FoundationGrammarPoint)

    async def get(
        self, foundation_id: UUID, grammar_point_id: str
    ) -> FoundationGrammarPoint | None:
        return await self.get_by_id((foundation_id, grammar_point_id))

    async def list_by_foundation(
        self, foundation_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[FoundationGrammarPoint]:
        stmt = (
            select(FoundationGrammarPoint)
            .where(FoundationGrammarPoint.foundation_id == foundation_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_grammar_point(
        self, grammar_point_id: str, *, offset: int = 0, limit: int = 100
    ) -> list[FoundationGrammarPoint]:
        stmt = (
            select(FoundationGrammarPoint)
            .where(
                FoundationGrammarPoint.grammar_point_id == grammar_point_id
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())


__all__ = [
    "PostgresFoundationGrammarPointRepository",
    "PostgresLessonKanjiRepository",
    "PostgresWordCharacterRepository",
    "PostgresWordKanjiRepository",
]
