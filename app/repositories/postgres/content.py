"""Bản cài đặt Postgres nhóm nội dung dùng chung — Database v2 §3.1."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Course,
    FoundationGrammarPoint,
    GrammarExample,
    GrammarFoundation,
    GrammarPoint,
    GrammarPointRelation,
    GrammarPointTag,
    GrammarSource,
    GrammarTag,
    Kanji,
    Lesson,
    Word,
    WordCharacter,
    WordOccurrence,
    WrittenCharacter,
)
from app.search_text import normalize_search_text, search_text_matches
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
        # Luật trùng chỉ theo written_form; dữ liệu cũ có nhóm đa
        # reading cùng form (27 nhóm live 13/12) nên KHÔNG
        # scalar_one_or_none (vỡ MultipleResultsFound): ưu tiên bản
        # khớp đúng reading, sau đó bản cũ nhất — xác định, không 500.
        stmt = (
            select(Word)
            .where(Word.written_form == written_form)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
            .order_by(
                (Word.reading != reading),
                Word.created_at,
                Word.id,
            )
        )
        rows = list((await self._session.execute(stmt)).scalars().all())
        return rows[0] if rows else None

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
        stmt = (
            select(Word)
            .where(Word.written_form == written_form)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
            .order_by(Word.created_at, Word.id)
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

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
    """Lần xuất hiện — không cờ, gỡ là xóa vật lý dòng.

    Business xóa mềm từ (Chủ tịch duyệt 13/12/2026): occurrence của
    từ đã xóa mềm GIỮ trong DB để khôi phục nguyên trạng, nhưng
    loại khỏi mọi đường đọc hiện hành (list/cache/counts/delta) —
    chỉ đường nội bộ cần occurrence của từ đã xóa mới truyền
    ``include_deleted_word=True``.
    """

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, WordOccurrence)

    @staticmethod
    def _word_visible_filters(*, only_public: bool = False) -> list:
        filters = [
            Word.is_deleted.is_(False),
            Word.is_activated.is_not(False),
        ]
        if only_public:
            filters.append(Word.is_public.is_(True))
        return filters

    async def list(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
        include_deleted_word: bool = False,
    ) -> list[WordOccurrence]:
        stmt = select(WordOccurrence)
        if not include_deleted_word:
            stmt = stmt.join(
                Word, Word.id == WordOccurrence.word_id
            ).where(*self._word_visible_filters(only_public=only_public))
        stmt = (
            stmt.where(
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
        include_deleted_word: bool = False,
    ) -> list[WordOccurrence]:
        stmt = select(WordOccurrence).where(
            WordOccurrence.lesson_id == lesson_id
        )
        if not include_deleted_word:
            stmt = stmt.join(
                Word, Word.id == WordOccurrence.word_id
            ).where(*self._word_visible_filters(only_public=only_public))
        stmt = (
            stmt.where(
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
        include_deleted_word: bool = False,
    ) -> list[WordOccurrence]:
        stmt = select(WordOccurrence).where(
            WordOccurrence.word_id == word_id
        )
        if not include_deleted_word:
            stmt = stmt.join(
                Word, Word.id == WordOccurrence.word_id
            ).where(*self._word_visible_filters(only_public=only_public))
        stmt = (
            stmt.where(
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
        """Counts occurrence chỉ tính từ đang hiện; version vẫn nhích
        khi từ xóa mềm/khôi phục (MAX gồm mốc sửa của từ chủ) để
        client delta nhận danh sách occurrence đã loại/khôi phục."""
        occ_public = (
            [WordOccurrence.is_public.is_(True)] if only_public else []
        )
        word_public = [Word.is_public.is_(True)] if only_public else []
        max_occ = func.max(WordOccurrence.edited_at).filter(*occ_public) \
            if occ_public else func.max(WordOccurrence.edited_at)
        max_word = func.max(
            func.coalesce(Word.edited_at, Word.created_at)
        )
        if word_public:
            max_word = max_word.filter(*word_public)
        count_agg = func.count().filter(
            *occ_public,
            *self._word_visible_filters(only_public=only_public),
        )
        stmt = (
            select(max_occ, max_word, count_agg)
            .select_from(WordOccurrence)
            .join(Word, Word.id == WordOccurrence.word_id)
        )
        row = (await self._session.execute(stmt)).one()
        stamps = [s for s in (row[0], row[1]) if s is not None]
        return (max(stamps) if stamps else None, row[2])


class PostgresGrammarPointRepository(
    PostgresEntityRepository[GrammarPoint], GrammarPointRepository
):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, GrammarPoint)

    async def lock_create(self, lesson_id: UUID) -> None:
        # Khóa giao dịch theo bài (như feedback-create): quét
        # dedupe trùng hệt phải đọc sau khi lượt song song trước
        # commit, không thì hai dòng trùng hệt cùng sống.
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"grammar-point-create:{lesson_id}"},
        )

    @staticmethod
    def _eager(stmt):
        return stmt.options(
            selectinload(GrammarPoint.example_rows),
            selectinload(GrammarPoint.tag_links).selectinload(
                GrammarPointTag.tag
            ),
            selectinload(GrammarPoint.relation_rows),
            selectinload(GrammarPoint.source),
        )

    async def get_by_id(
        self,
        entity_id,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
        for_update: bool = False,
    ):
        # Mọi đường đọc GrammarPoint phải eager-load extras V28 như
        # list_by_course. Trước đây get_by_id/list chung không nạp
        # quan hệ, property examples_list/source_title nuốt lỗi
        # lazy-load async/detached thành []/None nên /catalog/full
        # mất ví dụ + nguồn dù DB và /catalog/grammar đủ dữ liệu.
        # for_update như get_by_id chung: khóa dòng chính +
        # populate_existing để đường xóa mềm kiểm trạng thái người
        # thắng đã commit (tồn dư #990, override từng thiếu kw này
        # nên xóa ngữ pháp trên DB thật thành TypeError 500).
        stmt = self._eager(
            select(GrammarPoint)
            .where(self._pk_filter(entity_id))
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
        )
        if for_update:
            stmt = stmt.with_for_update().execution_options(
                populate_existing=True)
        point = (
            await self._session.execute(stmt)
        ).scalar_one_or_none()
        if point is not None:
            await self._attach_foundations([point])
        return point

    async def list(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[GrammarPoint]:
        """Danh sách chung cho catalog full/delta, sync và RAM cache.

        Giữ nguyên lọc hiển thị + thứ tự khóa chính của repository
        chung; chỉ thêm eager-load extras V28 và foundations để bản
        ORM giữ trong RAM serialize đủ examples_list/source_title/
        tags/relation_ids/foundation_ids sau khi session đóng.
        """
        stmt = self._eager(
            select(GrammarPoint)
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
        rows = list((await self._session.execute(stmt)).scalars().all())
        await self._attach_foundations(rows)
        return rows

    async def get_many_by_ids(
        self,
        entity_ids,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[GrammarPoint]:
        if not entity_ids:
            return []
        stmt = self._eager(
            select(GrammarPoint)
            .where(GrammarPoint.id.in_(entity_ids))
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
        )
        rows = list((await self._session.execute(stmt)).scalars().all())
        await self._attach_foundations(rows)
        return rows

    async def _attach_foundations(self, points) -> None:
        if not points:
            return
        ids = [p.id for p in points]
        rows = (await self._session.execute(
            select(FoundationGrammarPoint).where(
                FoundationGrammarPoint.grammar_point_id.in_(ids)
            )
        )).scalars().all()
        by_point: dict[str, list] = {}
        for r in rows:
            by_point.setdefault(r.grammar_point_id, []).append(
                r.foundation_id
            )
        for p in points:
            p._foundation_ids = by_point.get(p.id, [])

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
        stmt = self._eager(
            select(GrammarPoint)
            .where(GrammarPoint.lesson_id == lesson_id)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
            .order_by(GrammarPoint.sort_order, *self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        rows = list((await self._session.execute(stmt)).scalars().all())
        await self._attach_foundations(rows)
        return rows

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
        stmt = self._eager(select(GrammarPoint)).where(
            *self._visibility_filters(only_public=only_public)
        )
        if course_id is not None:
            stmt = stmt.where(GrammarPoint.course_id == course_id)
        if lesson_id is not None:
            stmt = stmt.where(GrammarPoint.lesson_id == lesson_id)
        stmt = stmt.order_by(
            GrammarPoint.sort_order, *self._pk_order()
        )
        if not query and not tag:
            stmt = stmt.offset(offset).limit(limit)
        rows = list((await self._session.execute(stmt)).scalars().all())
        if query or tag:
            # SQL ILIKE phan biet NFC/NFD va dau tieng Viet. Loc bang
            # chuan hoa dung chung tren tap ung vien khoa/bai (320
            # diem) roi moi phan trang, de query/data o dang nao cung
            # khop nhu frontend.
            tag_norm = normalize_search_text(tag).strip()
            filtered = []
            for point in rows:
                if query and not search_text_matches(
                    query,
                    point.title,
                    point.pattern,
                    point.usage,
                    point.meaning_vi,
                    point.formula,
                    point.notes,
                    point.search_keywords,
                    " ".join(
                        f"{example.get('sentence_jp', '')} "
                        f"{example.get('meaning_vi') or ''}"
                        for example in point.examples_list
                    ),
                ):
                    continue
                if tag_norm:
                    tag_values = {
                        normalize_search_text(value).strip()
                        for link in point.tag_links
                        if link.tag is not None
                        for value in (link.tag.name, link.tag.slug)
                    }
                    if tag_norm not in tag_values:
                        continue
                filtered.append(point)
            rows = filtered[offset : offset + limit]
        await self._attach_foundations(rows)
        return rows

    async def replace_grammar_extras(self, point, **extras) -> None:
        import re as _re
        from datetime import datetime as _dt, timezone as _tz
        from uuid import uuid4 as _uuid4

        now = _dt.now(_tz.utc)
        if extras.get("source_title"):
            title = extras["source_title"].strip()
            source = (await self._session.execute(
                select(GrammarSource).where(
                    GrammarSource.title == title
                )
            )).scalar_one_or_none()
            if source is None:
                source = GrammarSource(
                    id=_uuid4(), title=title,
                    url=extras.get("source_url"), accessed_at=now,
                )
                self._session.add(source)
                await self._session.flush()
            point.source_id = source.id
            point._source_title = title
        if extras.get("tags") is not None:
            await self._session.execute(
                delete(GrammarPointTag).where(
                    GrammarPointTag.grammar_point_id == point.id
                )
            )
            names = []
            for raw in extras["tags"]:
                name = str(raw).strip()
                if name and name.lower() not in [
                    n.lower() for n in names
                ]:
                    names.append(name)
            linked_names = []
            seen_tag_ids = set()
            for name in names:
                slug = _re.sub(
                    r"[^a-z0-9]+", "-", name.lower()
                ).strip("-") or name.lower()
                tag = (await self._session.execute(
                    select(GrammarTag).where(
                        or_(
                            GrammarTag.name == name,
                            GrammarTag.slug == slug,
                        )
                    )
                )).scalars().first()
                if tag is None:
                    tag = GrammarTag(
                        id=_uuid4(), name=name, slug=slug
                    )
                    self._session.add(tag)
                    await self._session.flush()
                # Hai tên khác nhau có thể khớp cùng một tag qua
                # name/slug; add link lần hai là trùng khóa chính.
                if tag.id in seen_tag_ids:
                    continue
                seen_tag_ids.add(tag.id)
                linked_names.append(name)
                self._session.add(GrammarPointTag(
                    grammar_point_id=point.id, grammar_tag_id=tag.id
                ))
            point._tags = sorted(linked_names)
        if extras.get("examples_list") is not None:
            await self._session.execute(
                delete(GrammarExample).where(
                    GrammarExample.grammar_point_id == point.id
                )
            )
            rows = []
            for i, ex in enumerate(extras["examples_list"]):
                data = ex if isinstance(ex, dict) else {
                    "sentence_jp": str(ex)
                }
                if not str(data.get("sentence_jp", "")).strip():
                    continue
                row = {
                    "sentence_jp": str(data["sentence_jp"]).strip(),
                    "reading": data.get("reading"),
                    "meaning_vi": data.get("meaning_vi"),
                    "sort_order": int(data.get("sort_order", i)),
                }
                rows.append(row)
                self._session.add(GrammarExample(
                    id=_uuid4(), grammar_point_id=point.id,
                    edited_at=now, **row,
                ))
            point._examples_list = rows
            point.examples = [r["sentence_jp"] for r in rows]
        if extras.get("relation_ids") is not None:
            await self._session.execute(
                delete(GrammarPointRelation).where(
                    GrammarPointRelation.grammar_point_id == point.id
                )
            )
            ids = [i for i in dict.fromkeys(extras["relation_ids"])
                   if i != point.id]
            for rid in ids:
                self._session.add(GrammarPointRelation(
                    grammar_point_id=point.id, related_point_id=rid
                ))
            point._relation_ids = ids
        if extras.get("foundation_ids") is not None:
            await self._session.execute(
                delete(FoundationGrammarPoint).where(
                    FoundationGrammarPoint.grammar_point_id == point.id
                )
            )
            ids = list(dict.fromkeys(extras["foundation_ids"]))
            for fid in ids:
                self._session.add(FoundationGrammarPoint(
                    foundation_id=fid, grammar_point_id=point.id
                ))
            point._foundation_ids = ids
        await self._session.flush()

    async def list_by_canonical(
        self,
        canonical_point_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[GrammarPoint]:
        stmt = self._eager(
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
        rows = list((await self._session.execute(stmt)).scalars().all())
        await self._attach_foundations(rows)
        return rows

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

    async def lock_create(self, key: str) -> None:
        # Khóa giao dịch theo slug/chủ đề (như feedback-create):
        # quét dedupe trùng hệt phải đọc sau khi lượt song song
        # trước commit; không slug thì không unique nào chốt.
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"foundation-create:{key}"},
        )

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

    async def get_by_slug(
        self, slug: str
    ) -> GrammarFoundation | None:
        stmt = select(GrammarFoundation).where(
            GrammarFoundation.slug == slug
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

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
