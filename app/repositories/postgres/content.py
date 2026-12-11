"""Bản cài đặt Postgres nhóm nội dung dùng chung — Database v2 §3.1."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select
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
from app.repositories.protocols.content import (
    CourseRepository,
    GrammarFoundationRepository,
    GrammarPointRepository,
    KanjiRepository,
    LessonRepository,
    WordOccurrenceRepository,
    WordRepository,
    WrittenCharacterRepository,
)
from .common import PostgresEntityRepository


class PostgresCourseRepository(
    PostgresEntityRepository[Course], CourseRepository
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Course)

    async def get_by_code(
        self,
        code: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> Course | None:
        stmt = select(Course).where(Course.code == code).where(
            *self._visibility_filters(
                include_deleted=include_deleted,
                include_inactive=include_inactive,
                only_public=only_public,
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        return await self._version_stats(
            Course.edited_at, only_public=only_public
        )


class PostgresLessonRepository(
    PostgresEntityRepository[Lesson], LessonRepository
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Lesson)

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
        stmt = (
            select(Lesson)
            .where(Lesson.course_id == course_id)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_by_course_and_name(
        self,
        course_id: UUID,
        name: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> Lesson | None:
        stmt = (
            select(Lesson)
            .where(Lesson.course_id == course_id)
            .where(Lesson.name == name)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        return await self._version_stats(
            Lesson.edited_at, only_public=only_public
        )


class PostgresWordRepository(
    PostgresEntityRepository[Word], WordRepository
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Word)

    async def get_by_pair(
        self,
        written_form: str,
        reading: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> Word | None:
        stmt = (
            select(Word)
            .where(Word.written_form == written_form)
            .where(Word.reading == reading)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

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
        stmt = (
            select(Word)
            .where(Word.lesson_id == lesson_id)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_ids(
        self,
        ids: list[UUID],
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[Word]:
        if not ids:
            return []
        stmt = (
            select(Word)
            .where(Word.id.in_(ids))
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
            .order_by(*self._pk_order())
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        # Từ mới chèn chưa có edited_at thì lấy created_at.
        return await self._version_stats(
            func.coalesce(Word.edited_at, Word.created_at),
            only_public=only_public,
        )


class PostgresWordOccurrenceRepository(
    PostgresEntityRepository[WordOccurrence], WordOccurrenceRepository
):
    """Lần xuất hiện — không cờ, gỡ là xóa vật lý dòng."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, WordOccurrence)

    async def get_by_lesson_and_word(
        self, lesson_id: UUID, word_id: UUID
    ) -> WordOccurrence | None:
        stmt = (
            select(WordOccurrence)
            .where(WordOccurrence.lesson_id == lesson_id)
            .where(WordOccurrence.word_id == word_id)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_by_lesson(
        self,
        lesson_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        only_public: bool = False,
    ) -> list[WordOccurrence]:
        stmt = (
            select(WordOccurrence)
            .where(WordOccurrence.lesson_id == lesson_id)
            .where(
                *self._visibility_filters(only_public=only_public)
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_word(
        self,
        word_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        only_public: bool = False,
    ) -> list[WordOccurrence]:
        stmt = (
            select(WordOccurrence)
            .where(WordOccurrence.word_id == word_id)
            .where(
                *self._visibility_filters(only_public=only_public)
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        return await self._version_stats(
            WordOccurrence.edited_at, only_public=only_public
        )


class PostgresGrammarPointRepository(
    PostgresEntityRepository[GrammarPoint], GrammarPointRepository
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, GrammarPoint)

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
        stmt = (
            select(GrammarPoint)
            .where(GrammarPoint.lesson_id == lesson_id)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_course(
        self,
        course_id: UUID | None = None,
        *,
        lesson_id: UUID | None = None,
        query: str | None = None,
        offset: int = 0,
        limit: int = 100,
        only_public: bool = False,
    ) -> list[GrammarPoint]:
        stmt = select(GrammarPoint).where(
            *self._visibility_filters(only_public=only_public)
        )
        if course_id is not None:
            stmt = stmt.where(GrammarPoint.course_id == course_id)
        if lesson_id is not None:
            stmt = stmt.where(GrammarPoint.lesson_id == lesson_id)
        if query:
            like = f"%{query}%"
            stmt = stmt.where(
                or_(
                    GrammarPoint.title.ilike(like),
                    GrammarPoint.pattern.ilike(like),
                )
            )
        stmt = (
            stmt.order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_canonical(
        self,
        canonical_point_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[GrammarPoint]:
        stmt = (
            select(GrammarPoint)
            .where(GrammarPoint.canonical_point_id == canonical_point_id)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        return await self._version_stats(
            GrammarPoint.edited_at, only_public=only_public
        )


class PostgresWrittenCharacterRepository(
    PostgresEntityRepository[WrittenCharacter], WrittenCharacterRepository
):
    """Ký tự viết — chỉ có is_deleted, KHÔNG có is_activated."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, WrittenCharacter)

    async def get_by_character(
        self,
        character: str,
        *,
        include_deleted: bool = False,
        only_public: bool = False,
    ) -> WrittenCharacter | None:
        stmt = (
            select(WrittenCharacter)
            .where(WrittenCharacter.character == character)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    only_public=only_public,
                )
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_by_type(
        self,
        character_type: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        only_public: bool = False,
    ) -> list[WrittenCharacter]:
        stmt = (
            select(WrittenCharacter)
            .where(WrittenCharacter.character_type == character_type)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    only_public=only_public,
                )
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_lesson(
        self,
        lesson_id: UUID,
        *,
        include_deleted: bool = False,
        only_public: bool = False,
    ) -> list[WrittenCharacter]:
        stmt = (
            select(WrittenCharacter)
            .join(
                WordCharacter,
                WordCharacter.character_id == WrittenCharacter.id,
            )
            .join(
                WordOccurrence,
                WordOccurrence.word_id == WordCharacter.word_id,
            )
            .where(WordOccurrence.lesson_id == lesson_id)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    only_public=only_public,
                )
            )
            .distinct()
            .order_by(WrittenCharacter.character)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        return await self._version_stats(
            WrittenCharacter.edited_at, only_public=only_public
        )


class PostgresKanjiRepository(
    PostgresEntityRepository[Kanji], KanjiRepository
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Kanji)

    async def get_by_character(
        self,
        character: str,
        *,
        include_deleted: bool = False,
    ) -> Kanji | None:
        stmt = (
            select(Kanji)
            .where(Kanji.character == character)
            .where(
                *self._visibility_filters(include_deleted=include_deleted)
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        return await self._version_stats(
            Kanji.edited_at, only_public=only_public
        )


class PostgresGrammarFoundationRepository(
    PostgresEntityRepository[GrammarFoundation], GrammarFoundationRepository
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, GrammarFoundation)

    async def list_by_topic(
        self,
        topic: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
    ) -> list[GrammarFoundation]:
        stmt = (
            select(GrammarFoundation)
            .where(GrammarFoundation.topic == topic)
            .where(
                *self._visibility_filters(include_deleted=include_deleted)
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        return await self._version_stats(
            GrammarFoundation.edited_at, only_public=only_public
        )


__all__ = [
    "PostgresCourseRepository",
    "PostgresGrammarFoundationRepository",
    "PostgresGrammarPointRepository",
    "PostgresKanjiRepository",
    "PostgresLessonRepository",
    "PostgresWordOccurrenceRepository",
    "PostgresWordRepository",
    "PostgresWrittenCharacterRepository",
]
