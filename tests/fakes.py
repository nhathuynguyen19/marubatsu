"""Fake repository (in-memory) cho unit test service — Marubatsu.

Cài đặt các Protocol ở ``app.repositories.protocols`` bằng dict, KHÔNG
chạm DB. Ép một số UNIQUE như DB thật (cặp từ Kho, cặp custom của
user, occurrence (bài, từ), tiến độ (user, từ)) để bắt lỗi service
thêm trùng — lỗi ném ra là ValueError (test chỉ cần thấy thất bại).
"""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Generic, TypeVar

from app.models import (
    Course,
    CustomWord,
    Feedback,
    GradeHistory,
    GrammarFoundation,
    GrammarPoint,
    Kanji,
    LearningProgress,
    Lesson,
    RefreshToken,
    User,
    UserConsent,
    UserStudyState,
    Word,
    WordCharacter,
    WordKanji,
    WordOccurrence,
    WrittenCharacter,
)
from app.repositories.protocols.common import EntityId, Include, T
from app.search_text import normalize_search_text, search_text_matches

ModelT = TypeVar("ModelT")

# Mốc "rất xưa" để xếp dòng chưa có created_at xuống cuối khi sắp
# mới nhất trước (fake không có server_default như Postgres).
_MIN_DT = datetime.min.replace(tzinfo=timezone.utc)


class FakeSession:
    """Session giả — đếm commit/rollback (service tự commit).

    ``execute`` chỉ hỗ trợ lệnh DELETE ... WHERE user_id = :uid mà
    service dùng để dọn bảng không có repository riêng (ranking khi
    xóa tài khoản, DPIA 14/12): xóa dòng khớp trong FakeStore.
    """

    def __init__(self, store: "FakeStore | None" = None) -> None:
        self.commits = 0
        self.rollbacks = 0
        self._store = store
        self.info: dict = {}

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1

    async def flush(self) -> None:
        pass

    def add(self, row) -> None:
        if self._store is not None:
            self._store.table(type(row))[self._store.pk(row)] = row

    @asynccontextmanager
    async def begin_nested(self):
        # Savepoint giả: chụp bảng lúc vào, lỗi thì khôi phục
        # đúng phần đã ghi trong savepoint (entity sửa tại chỗ
        # không khôi phục được — đủ cho test race insert).
        snapshot = (
            {
                model: dict(rows)
                for model, rows in self._store.tables.items()
            }
            if self._store is not None
            else None
        )
        try:
            yield
        except Exception:
            if snapshot is not None:
                self._store.tables = snapshot
            raise

    async def scalar(self, statement):
        # A126 word_links: select WrittenCharacter/Kanji by character.
        if self._store is None:
            return None
        params = statement.compile().params
        character = next(
            (v for k, v in params.items()
             if k.startswith("character")), None)
        for model, rows in self._store.tables.items():
            if model.__name__ not in ("WrittenCharacter", "Kanji"):
                continue
            if model.__tablename__ not in str(statement):
                continue
            for row in rows.values():
                if getattr(row, "character", None) == character:
                    return row
        return None

    async def execute(self, statement):
        from sqlalchemy.sql.dml import Delete, Update

        # V41: thu hồi phiên quản lý/máy tin cậy/refresh bằng
        # UPDATE revoked_at; fake không có các bảng đó thì no-op.
        if isinstance(statement, Update) and statement.table.name in (
            "management_sessions", "trusted_devices",
            "refresh_tokens",
        ):
            return 0
        if self._store is None or not isinstance(statement, Delete):
            raise NotImplementedError(
                "FakeSession.execute chỉ hỗ trợ DELETE theo user_id"
            )
        params = statement.compile().params
        user_id = next(
            (v for k, v in params.items() if k.startswith("user_id")),
            None,
        )
        word_id = next(
            (v for k, v in params.items() if k.startswith("word_id")),
            None,
        )
        table_name = statement.table.name
        removed = 0
        for model, rows in list(self._store.tables.items()):
            if getattr(model, "__tablename__", None) != table_name:
                continue
            for pk in [
                pk for pk, row in rows.items()
                if (user_id is not None
                        and getattr(row, "user_id", None) == user_id)
                or (word_id is not None
                        and getattr(row, "word_id", None) == word_id)
            ]:
                del rows[pk]
                removed += 1
        return removed


class FakeStore:
    """Kho bảng chung — mọi fake repo cùng đọc/ghi một store."""

    def __init__(self) -> None:
        self.tables: dict[type, dict[Any, Any]] = {}

    def table(self, model: type[ModelT]) -> dict[Any, ModelT]:
        return self.tables.setdefault(model, {})

    @staticmethod
    def pk(entity: Any) -> Any:
        values = tuple(
            getattr(entity, col.name)
            for col in entity.__table__.primary_key.columns
        )
        return values[0] if len(values) == 1 else values


def _visible(
    entity: Any,
    *,
    include_deleted: bool,
    include_inactive: bool,
    only_public: bool = False,
) -> bool:
    # None = chưa set (default chỉ chạy lúc INSERT) → coi như giá trị
    # mặc định của DB: is_deleted=False, is_activated=True,
    # is_public=True (dòng Kho mặc định công khai).
    if getattr(entity, "is_deleted", False) is True and not include_deleted:
        return False
    if (
        getattr(entity, "is_activated", True) is False
        and not include_inactive
    ):
        return False
    # Q2 cache server (V10): only_public=True thì loại dòng nháp
    # (is_public=false). Dòng chưa set is_public (None) coi như
    # công khai — giống default TRUE của DB.
    if only_public and getattr(entity, "is_public", True) is False:
        return False
    return True


def _page(rows: list, *, offset: int, limit: int) -> list:
    return rows[offset : offset + limit]


class FakeEntityRepository(Generic[T]):
    """CRUD chung trên dict — theo đúng ngữ nghĩa CommonRepository."""

    def __init__(self, store: FakeStore, model: type[T]) -> None:
        self._store = store
        self._model = model

    # -- CRUD chung ----------------------------------------------------

    def _rows(self) -> list[T]:
        return list(self._store.table(self._model).values())

    def _sorted(self, rows: list[T]) -> list[T]:
        return sorted(rows, key=lambda e: self._store.pk(e))

    async def get_by_id(
        self,
        entity_id: EntityId,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
        for_update: bool = False,
    ) -> T | None:
        # Fake một luồng: for_update không đổi ngữ nghĩa đọc.
        key = entity_id if isinstance(entity_id, tuple) else (entity_id,)
        row = self._store.table(self._model).get(
            key[0] if len(key) == 1 else key
        )
        if row is None:
            return None
        if not _visible(
            row,
            include_deleted=include_deleted,
            include_inactive=include_inactive,
            only_public=only_public,
        ):
            return None
        return row

    async def list(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[T]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
                only_public=only_public,
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    async def add(self, entity: T) -> T:
        self._assign_id(entity)
        self._check_unique(entity, exclude=None)
        self._store.table(self._model)[self._store.pk(entity)] = entity
        return entity

    async def update(self, entity: T) -> T:
        self._store.table(self._model)[self._store.pk(entity)] = entity
        return entity

    async def delete(self, entity: T) -> None:
        row = self._store.table(self._model)[self._store.pk(entity)]
        if hasattr(row, "is_deleted"):
            row.is_deleted = True
        elif hasattr(row, "is_activated"):
            row.is_activated = False
        else:
            del self._store.table(self._model)[self._store.pk(entity)]

    async def hard_delete(self, entity: T) -> None:
        self._store.table(self._model).pop(self._store.pk(entity), None)

    async def restore(self, entity: T) -> T:
        row = self._store.table(self._model)[self._store.pk(entity)]
        if hasattr(row, "is_deleted"):
            row.is_deleted = False
        return row

    async def count(
        self,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> int:
        return len(
            [
                r
                for r in self._rows()
                if _visible(
                    r,
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            ]
        )

    async def exists(
        self,
        entity_id: EntityId,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> bool:
        return await self.get_by_id(
            entity_id,
            include_deleted=include_deleted,
            include_inactive=include_inactive,
        ) is not None

    # -- Version tổng hợp cho cache-delta ------------------------------

    def _version_stamp(self, row: T) -> datetime | None:
        """Mốc thay đổi của một dòng — mặc định edited_at (V5)."""
        return getattr(row, "edited_at", None)

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        """(timestamp thay đổi mới nhất, số dòng visible) — COUNT +
        MAX tổng hợp cho GET /sync/version; None khi chưa có
        timestamp nào (service đổi thành epoch 1970).

        MAX tính trên MỌI dòng (kể cả đã xóa mềm): xóa mềm đã đóng
        dấu `edited_at` nên phải làm version nhích — giống Postgres
        (xem `PostgresEntityRepository._version_stats`). COUNT chỉ
        đếm dòng visible.

        Q2 cache server (V10): ``only_public=True`` thì MAX + COUNT
        chỉ tính trên dòng công khai (MAX vẫn tính cả dòng công khai
        đã xóa mềm)."""
        all_rows = list(self._rows())
        if only_public:
            all_rows = [
                r
                for r in all_rows
                if _visible(
                    r,
                    include_deleted=True,
                    include_inactive=True,
                    only_public=True,
                )
            ]
        visible = [
            r
            for r in all_rows
            if _visible(
                r,
                include_deleted=False,
                include_inactive=False,
                only_public=only_public,
            )
        ]
        stamps = [
            stamp
            for stamp in (self._version_stamp(r) for r in all_rows)
            if stamp is not None
        ]
        return (max(stamps) if stamps else None, len(visible))

    # -- Nạp kèm + thêm loạt -------------------------------------------

    async def get_by_id_with_includes(
        self,
        entity_id: EntityId,
        *relationships: Include,
        include_deleted: bool = False,
        include_inactive: bool = False,
        for_update: bool = False,
    ) -> T | None:
        row = await self.get_by_id(
            entity_id,
            include_deleted=include_deleted,
            include_inactive=include_inactive,
            for_update=for_update,
        )
        if row is not None:
            self._load_includes(row, relationships)
        return row

    async def get_list_with_includes(
        self,
        *relationships: Include,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[T]:
        rows = await self.list(
            offset=offset,
            limit=limit,
            include_deleted=include_deleted,
            include_inactive=include_inactive,
        )
        for row in rows:
            self._load_includes(row, relationships)
        return rows

    async def get_many_by_ids(
        self,
        entity_ids,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[T]:
        rows = []
        for entity_id in entity_ids:
            row = await self.get_by_id(
                entity_id,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
                only_public=only_public,
            )
            if row is not None:
                rows.append(row)
        return rows

    async def add_range(self, entities: list[T]) -> list[T]:
        for entity in entities:
            await self.add(entity)
        return entities

    async def update_range(self, entities: list[T]) -> list[T]:
        for entity in entities:
            await self.update(entity)
        return entities

    # -- Mở rộng cho subclass ------------------------------------------

    def _assign_id(self, entity: T) -> None:
        pk_cols = list(entity.__table__.primary_key.columns)
        if len(pk_cols) == 1 and getattr(entity, pk_cols[0].name) is None:
            setattr(entity, pk_cols[0].name, uuid.uuid4())

    def _check_unique(self, entity: T, exclude: Any) -> None:
        """Ép UNIQUE như DB — subclass ghi đè."""

    def _load_includes(self, row: T, relationships: tuple) -> None:
        """Nạp quan hệ từ store — subclass ghi đè khi service cần.
        Mặc định không làm gì (tránh chạm relationship chưa nạp trên
        instance tách khỏi session)."""
        return None


# -- Nhóm nội dung ------------------------------------------------------


class FakeCourseRepository(FakeEntityRepository[Course]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, Course)

    async def get_by_code(
        self,
        code: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> Course | None:
        for row in self._rows():
            if row.code == code and _visible(
                row,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
                only_public=only_public,
            ):
                return row
        return None


class FakeLessonRepository(FakeEntityRepository[Lesson]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, Lesson)

    async def list_by_course(
        self,
        course_id,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[Lesson]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.course_id == course_id
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
                only_public=only_public,
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    async def get_by_course_and_name(
        self,
        course_id,
        name: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> Lesson | None:
        for row in self._rows():
            if (
                row.course_id == course_id
                and row.name == name
                and _visible(
                    row,
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            ):
                return row
        return None


class FakeWordRepository(FakeEntityRepository[Word]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, Word)

    def _check_unique(self, entity: Word, exclude: Any) -> None:
        for row in self._rows():
            if row is exclude or row.id == entity.id:
                continue
            if (
                row.written_form == entity.written_form
                and row.reading == entity.reading
            ):
                raise ValueError("UNIQUE(written_form, reading)")

    async def get_by_pair(
        self,
        written_form: str,
        reading: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> Word | None:
        rows = await self.list_by_written_form(
            written_form,
            offset=0,
            limit=100000,
            include_deleted=include_deleted,
            include_inactive=include_inactive,
            only_public=only_public,
        )
        if not rows:
            return None
        rows.sort(key=lambda r: (r.reading != reading,))
        return rows[0]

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
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.written_form == written_form
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
                only_public=only_public,
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    def _version_stamp(self, row: Word) -> datetime | None:
        # Từ mới chèn chưa có edited_at thì lấy created_at — giống
        # MAX(COALESCE(edited_at, created_at)) ở Postgres.
        return (
            row.edited_at
            if row.edited_at is not None
            else row.created_at
        )

    async def hard_delete(self, entity: Word) -> None:
        """Xóa hẳn từ + các dòng con do từ sở hữu — giống cascade
        "all, delete-orphan" trên Word ở Postgres (occurrences /
        tiến độ / ký tự / kanji). Service không còn xóa tay từng
        dòng con nữa nên fake phải làm cascade này, không thì test
        fake lệch với Postgres thật (xóa từ xong occurrences /
        tiến độ vẫn còn)."""
        word_id = entity.id
        await super().hard_delete(entity)
        for model in (
            WordOccurrence,
            LearningProgress,
            WordCharacter,
            WordKanji,
        ):
            table = self._store.table(model)
            for key in [
                k for k, row in table.items() if row.word_id == word_id
            ]:
                del table[key]

    async def list_by_lesson(
        self,
        lesson_id,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[Word]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.lesson_id == lesson_id
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
                only_public=only_public,
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    async def list_by_ids(
        self,
        ids,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[Word]:
        wanted = set(ids)
        return [
            r
            for r in self._sorted(self._rows())
            if r.id in wanted
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
                only_public=only_public,
            )
        ]

    def _load_includes(self, row: Word, relationships: tuple) -> None:
        for rel in relationships:
            name = rel if isinstance(rel, str) else rel.key
            if name == "progress_rows":
                row.progress_rows = [
                    p
                    for p in self._store.table(LearningProgress).values()
                    if p.word_id == row.id
                ]
            elif name == "character_links":
                row.character_links = [
                    c
                    for c in self._store.table(WordCharacter).values()
                    if c.word_id == row.id
                ]


class FakeWordOccurrenceRepository(FakeEntityRepository[WordOccurrence]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, WordOccurrence)

    def _word_visible(self, occ, *, only_public=False) -> bool:
        word = self._store.table(Word).get(occ.word_id)
        if word is None:
            return False
        return _visible(
            word,
            include_deleted=False,
            include_inactive=False,
            only_public=only_public,
        )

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
        rows = [
            r
            for r in self._sorted(self._rows())
            if _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
                only_public=only_public,
            )
            and (
                include_deleted_word
                or self._word_visible(r, only_public=only_public)
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    async def version_stats(
        self, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        stamps = []
        count = 0
        for occ in self._rows():
            if only_public and getattr(occ, "is_public", True) is False:
                continue
            word = self._store.table(Word).get(occ.word_id)
            if word is not None and not (
                only_public
                and getattr(word, "is_public", True) is False
            ):
                stamp = word.edited_at or word.created_at
                if stamp is not None:
                    stamps.append(stamp)
            if occ.edited_at is not None:
                stamps.append(occ.edited_at)
            if self._word_visible(occ, only_public=only_public):
                count += 1
        return (max(stamps) if stamps else None, count)

    def _check_unique(self, entity: WordOccurrence, exclude: Any) -> None:
        for row in self._rows():
            if row is exclude or row.id == entity.id:
                continue
            if (
                row.lesson_id == entity.lesson_id
                and row.word_id == entity.word_id
            ):
                raise ValueError("UNIQUE(lesson_id, word_id)")

    async def get_by_lesson_and_word(
        self, lesson_id, word_id
    ) -> WordOccurrence | None:
        for row in self._rows():
            if row.lesson_id == lesson_id and row.word_id == word_id:
                return row
        return None

    async def list_by_lesson(
        self,
        lesson_id,
        *,
        offset: int = 0,
        limit: int = 100,
        only_public: bool = False,
        include_deleted_word: bool = False,
    ) -> list[WordOccurrence]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.lesson_id == lesson_id
            and _visible(r, include_deleted=True, include_inactive=True, only_public=only_public)
            and (include_deleted_word or self._word_visible(r, only_public=only_public))
        ]
        return _page(rows, offset=offset, limit=limit)

    async def list_by_word(
        self,
        word_id,
        *,
        offset: int = 0,
        limit: int = 100,
        only_public: bool = False,
        include_deleted_word: bool = False,
    ) -> list[WordOccurrence]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.word_id == word_id
            and _visible(r, include_deleted=True, include_inactive=True, only_public=only_public)
            and (include_deleted_word or self._word_visible(r, only_public=only_public))
        ]
        return _page(rows, offset=offset, limit=limit)


class FakeGrammarPointRepository(FakeEntityRepository[GrammarPoint]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, GrammarPoint)

    async def lock_create(self, lesson_id) -> None:
        # Fake một tiến trình: không có transaction song song thật.
        return None

    async def list_by_lesson(
        self,
        lesson_id,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[GrammarPoint]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.lesson_id == lesson_id
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
                only_public=only_public,
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    async def list_by_course(
        self,
        course_id=None,
        *,
        lesson_id=None,
        query: str | None = None,
        tag: str | None = None,
        offset: int = 0,
        limit: int = 100,
        only_public: bool = False,
    ) -> list[GrammarPoint]:
        def _hit(r):
            if not query:
                return True
            return search_text_matches(
                query,
                r.title,
                r.pattern,
                r.usage,
                r.meaning_vi,
                r.formula,
                r.notes,
                r.search_keywords,
                " ".join(
                    str(e.get("sentence_jp", "")) + " "
                    + str(e.get("meaning_vi") or "")
                    for e in r.examples_list
                ),
            )

        tag_norm = normalize_search_text(tag).strip()
        rows = [
            r
            for r in self._sorted(self._rows())
            if (course_id is None or r.course_id == course_id)
            and (lesson_id is None or r.lesson_id == lesson_id)
            and _hit(r)
            and (
                not tag_norm
                or tag_norm
                in [normalize_search_text(t).strip() for t in r.tags]
            )
            and _visible(r, include_deleted=False, include_inactive=False, only_public=only_public)
        ]
        return _page(rows, offset=offset, limit=limit)

    async def replace_grammar_extras(self, point, **extras) -> None:
        if extras.get("tags") is not None:
            point._tags = sorted({
                str(t).strip() for t in extras["tags"] if str(t).strip()
            })
        if extras.get("examples_list") is not None:
            rows = []
            for i, ex in enumerate(extras["examples_list"]):
                data = ex if isinstance(ex, dict) else {
                    "sentence_jp": str(ex)
                }
                if str(data.get("sentence_jp", "")).strip():
                    rows.append({
                        "sentence_jp": str(data["sentence_jp"]).strip(),
                        "reading": data.get("reading"),
                        "meaning_vi": data.get("meaning_vi"),
                        "sort_order": int(data.get("sort_order", i)),
                    })
            point._examples_list = rows
            point.examples = [r["sentence_jp"] for r in rows]
        if extras.get("relation_ids") is not None:
            point._relation_ids = [
                i for i in dict.fromkeys(extras["relation_ids"])
                if i != point.id
            ]
        if extras.get("foundation_ids") is not None:
            point._foundation_ids = list(
                dict.fromkeys(extras["foundation_ids"])
            )
        if extras.get("source_title"):
            point._source_title = extras["source_title"].strip()

    async def list_by_canonical(
        self,
        canonical_point_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[GrammarPoint]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.canonical_point_id == canonical_point_id
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
            )
        ]
        return _page(rows, offset=offset, limit=limit)


class FakeKanjiRepository(FakeEntityRepository[Kanji]):
    """Fake kanji — version_stats kế thừa từ FakeEntityRepository
    (đọc `edited_at`, V11); tìm theo mặt chữ cho preload nhóm
    kanji_table (bước 1 cache server)."""

    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, Kanji)

    async def get_by_character(
        self,
        character: str,
        *,
        include_deleted: bool = False,
    ) -> Kanji | None:
        for row in self._rows():
            if row.character == character and _visible(
                row,
                include_deleted=include_deleted,
                include_inactive=True,
            ):
                return row
        return None


class FakeGrammarFoundationRepository(
    FakeEntityRepository[GrammarFoundation]
):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, GrammarFoundation)

    async def lock_create(self, key) -> None:
        # Fake một tiến trình: không có transaction song song thật.
        return None

    async def add(self, entity: GrammarFoundation) -> GrammarFoundation:
        # Áp giá trị mặc định phía server như Postgres (server_default):
        # is_deleted=False — service không set.
        if entity.is_deleted is None:
            entity.is_deleted = False
        if getattr(entity, "tags", None) is None:
            entity.tags = []
        if getattr(entity, "sort_order", None) is None:
            entity.sort_order = 0
        return await super().add(entity)

    async def list_by_topic(
        self,
        topic: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
    ) -> list[GrammarFoundation]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.topic == topic
            and _visible(
                r, include_deleted=include_deleted, include_inactive=True
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    async def get_by_slug(self, slug: str):
        for row in self._rows():
            if getattr(row, "slug", None) == slug:
                return row
        return None

class FakeWrittenCharacterRepository(FakeEntityRepository[WrittenCharacter]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, WrittenCharacter)

    async def list_by_lesson(
        self,
        lesson_id,
        *,
        include_deleted: bool = False,
        only_public: bool = False,
    ) -> list[WrittenCharacter]:
        word_ids = {
            occ.word_id
            for occ in self._store.table(WordOccurrence).values()
            if occ.lesson_id == lesson_id
        }
        char_ids = {
            link.character_id
            for link in self._store.table(WordCharacter).values()
            if link.word_id in word_ids
        }
        rows = [
            r
            for r in self._rows()
            if r.id in char_ids
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=True,
                only_public=only_public,
            )
        ]
        return sorted(rows, key=lambda r: r.character)

    async def get_by_character(
        self,
        character: str,
        *,
        include_deleted: bool = False,
        only_public: bool = False,
    ) -> WrittenCharacter | None:
        for row in self._rows():
            if row.character == character and _visible(
                row,
                include_deleted=include_deleted,
                include_inactive=True,
                only_public=only_public,
            ):
                return row
        return None

    async def list_by_type(
        self,
        character_type: str,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        only_public: bool = False,
    ) -> list[WrittenCharacter]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.character_type == character_type
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=True,
                only_public=only_public,
            )
        ]
        return _page(rows, offset=offset, limit=limit)


class FakeWordCharacterRepository(FakeEntityRepository[WordCharacter]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, WordCharacter)

    async def get(
        self, word_id, character_id, position_in_word: int
    ) -> WordCharacter | None:
        for row in self._rows():
            if (
                row.word_id == word_id
                and row.character_id == character_id
                and row.position_in_word == position_in_word
            ):
                return row
        return None

    async def list_by_word(
        self, word_id, *, offset: int = 0, limit: int = 100
    ) -> list[WordCharacter]:
        rows = sorted(
            [r for r in self._rows() if r.word_id == word_id],
            key=lambda r: r.position_in_word,
        )
        return _page(rows, offset=offset, limit=limit)

    async def list_by_character(
        self, character_id, *, offset: int = 0, limit: int = 100
    ) -> list[WordCharacter]:
        rows = [
            r for r in self._sorted(self._rows()) if r.character_id == character_id
        ]
        return _page(rows, offset=offset, limit=limit)


class FakeWordKanjiRepository(FakeEntityRepository[WordKanji]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, WordKanji)

    async def get(self, word_id, kanji_id) -> WordKanji | None:
        for row in self._rows():
            if row.word_id == word_id and row.kanji_id == kanji_id:
                return row
        return None

    async def list_by_word(
        self, word_id, *, offset: int = 0, limit: int = 100
    ) -> list[WordKanji]:
        rows = [r for r in self._sorted(self._rows()) if r.word_id == word_id]
        return _page(rows, offset=offset, limit=limit)

    async def list_by_kanji(
        self, kanji_id, *, offset: int = 0, limit: int = 100
    ) -> list[WordKanji]:
        rows = [
            r for r in self._sorted(self._rows()) if r.kanji_id == kanji_id
        ]
        return _page(rows, offset=offset, limit=limit)


# -- Nhóm người dùng & học tập -------------------------------------------


class FakeCustomWordRepository(FakeEntityRepository[CustomWord]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, CustomWord)

    async def lock_create(self, user_id) -> None:
        # Fake một tiến trình: không có transaction song song thật.
        return None

    def _check_unique(self, entity: CustomWord, exclude: Any) -> None:
        for row in self._rows():
            if row is exclude or row.id == entity.id:
                continue
            if (
                row.user_id == entity.user_id
                and row.written_form == entity.written_form
                and row.reading == entity.reading
            ):
                raise ValueError("UNIQUE(user_id, written_form, reading)")

    async def get_by_user_pair(
        self,
        user_id,
        written_form: str,
        reading: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> CustomWord | None:
        for row in self._rows():
            if (
                row.user_id == user_id
                and row.written_form == written_form
                and row.reading == reading
                and _visible(
                    row,
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            ):
                return row
        return None

    async def list_by_user(
        self,
        user_id,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[CustomWord]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.user_id == user_id
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    async def list_by_word_id(
        self,
        word_id,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[CustomWord]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.word_id == word_id
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    async def list_by_lesson(
        self,
        lesson_id,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[CustomWord]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.lesson_id == lesson_id
            and _visible(
                r,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    async def list_by_pair(
        self, written_form, reading, *, offset=0, limit=100
    ) -> list[CustomWord]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.written_form == written_form
            and r.reading == reading
            and _visible(
                r, include_deleted=False, include_inactive=False
            )
        ]
        return _page(rows, offset=offset, limit=limit)

    def _load_includes(self, row: CustomWord, relationships: tuple) -> None:
        for rel in relationships:
            name = rel if isinstance(rel, str) else rel.key
            if name == "progress_rows":
                row.progress_rows = [
                    p
                    for p in self._store.table(LearningProgress).values()
                    if p.custom_word_id == row.id
                ]


class FakeLearningProgressRepository(FakeEntityRepository[LearningProgress]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, LearningProgress)

    def _check_unique(self, entity: LearningProgress, exclude: Any) -> None:
        for row in self._rows():
            if row is exclude or row.id == entity.id:
                continue
            if (
                entity.word_id is not None
                and row.user_id == entity.user_id
                and row.word_id == entity.word_id
            ):
                raise ValueError("UNIQUE(user_id, word_id)")
            if (
                entity.custom_word_id is not None
                and row.user_id == entity.user_id
                and row.custom_word_id == entity.custom_word_id
            ):
                raise ValueError("UNIQUE(user_id, custom_word_id)")

    async def get_by_user_word(
        self, user_id, word_id, *, for_update=False
    ) -> LearningProgress | None:
        for row in self._rows():
            if row.user_id == user_id and row.word_id == word_id:
                return row
        return None

    async def get_by_user_custom_word(
        self, user_id, custom_word_id, *, for_update=False
    ) -> LearningProgress | None:
        for row in self._rows():
            if (
                row.user_id == user_id
                and row.custom_word_id == custom_word_id
            ):
                return row
        return None

    async def list_by_word(
        self, word_id, *, offset: int = 0, limit: int = 100
    ) -> list[LearningProgress]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.word_id == word_id
        ]
        return _page(rows, offset=offset, limit=limit)

    async def list_by_user_targets(
        self, user_id, *, word_ids, custom_word_ids
    ) -> list[LearningProgress]:
        word_set = set(word_ids)
        custom_set = set(custom_word_ids)
        return [
            row
            for row in self._rows()
            if row.user_id == user_id
            and (
                (row.word_id is not None and row.word_id in word_set)
                or (
                    row.custom_word_id is not None
                    and row.custom_word_id in custom_set
                )
            )
        ]

    async def list_by_user(
        self,
        user_id,
        *,
        mastery_level: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[LearningProgress]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.user_id == user_id
            and (mastery_level is None or r.mastery_level == mastery_level)
        ]
        return _page(rows, offset=offset, limit=limit)

    async def delete_by_user(self, user_id) -> int:
        table = self._store.table(LearningProgress)
        doomed = [
            pk for pk, row in table.items() if row.user_id == user_id
        ]
        for pk in doomed:
            del table[pk]
        return len(doomed)



class FakeGradeHistoryRepository(FakeEntityRepository[GradeHistory]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, GradeHistory)

    async def has_event(self, user_id, client_event_id) -> bool:
        return any(
            r.user_id == user_id
            and r.client_event_id == client_event_id
            for r in self._rows()
        )

    async def add_if_absent(self, row: GradeHistory) -> bool:
        if row.client_event_id and await self.has_event(
            row.user_id, row.client_event_id
        ):
            return False
        if row.created_at is None:
            row.created_at = datetime.now(timezone.utc)
        await super().add(row)
        return True

    async def list_by_user(
        self, user_id, *, offset: int = 0, limit: int = 100,
        word_id=None, custom_word_id=None,
    ) -> list[GradeHistory]:
        rows = [
            r for r in self._rows()
            if r.user_id == user_id
            and getattr(r, "rolled_back_at", None) is None
            and (word_id is None or r.word_id == word_id)
            and (custom_word_id is None
                 or r.custom_word_id == custom_word_id)
        ]
        rows.sort(
            key=lambda r: (r.graded_at, r.created_at or _MIN_DT),
            reverse=True,
        )
        return _page(rows, offset=offset, limit=limit)

    async def delete_by_user(self, user_id) -> int:
        table = self._store.table(GradeHistory)
        doomed = [
            pk for pk, row in table.items() if row.user_id == user_id
        ]
        for pk in doomed:
            del table[pk]
        return len(doomed)


    async def latest_for_target(self, user_id, *, word_id=None,
                                custom_word_id=None, for_update=False,
                                include_void=False):
        rows = [r for r in self._rows()
                if r.user_id == user_id
                and (include_void
                     or getattr(r, "rolled_back_at", None) is None)
                and (word_id is None or r.word_id == word_id)
                and (custom_word_id is None
                     or r.custom_word_id == custom_word_id)]
        rows.sort(key=lambda r: (r.graded_at, r.created_at),
                  reverse=True)
        return rows[0] if rows else None

    async def get_by_event(self, user_id, client_event_id):
        return next((r for r in self._rows()
                     if r.user_id == user_id
                     and r.client_event_id == client_event_id), None)

    async def get_by_rollback_event(self, user_id, rollback_event_id):
        return next((r for r in self._rows()
                     if r.user_id == user_id
                     and getattr(r, "rollback_event_id", None)
                     == rollback_event_id), None)


class FakeUserStudyStateRepository(FakeEntityRepository[UserStudyState]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, UserStudyState)

    async def lock_create(self, user_id) -> None:
        # Fake một tiến trình: không có transaction song song thật.
        return None

    async def get_by_user_scope(
        self, user_id, scope_key: str
    ) -> UserStudyState | None:
        return self._store.table(UserStudyState).get((user_id, scope_key))

    async def list_by_user(
        self, user_id, *, offset: int = 0, limit: int = 100
    ) -> list[UserStudyState]:
        rows = [
            r for r in self._sorted(self._rows()) if r.user_id == user_id
        ]
        return _page(rows, offset=offset, limit=limit)

    async def list_by_current_word(
        self, word_id, *, offset: int = 0, limit: int = 100
    ) -> list[UserStudyState]:
        rows = [
            r
            for r in self._sorted(self._rows())
            if r.current_word_id == word_id
        ]
        return _page(rows, offset=offset, limit=limit)

    async def count_word_refs(self, word_id) -> tuple[int, int]:
        rows = self._rows()
        return (
            sum(1 for r in rows if r.current_word_id == word_id),
            sum(
                1
                for r in rows
                if isinstance(r.checkpoint, dict)
                and str(r.checkpoint.get("id")) == str(word_id)
            ),
        )

    async def upsert(self, state: UserStudyState) -> UserStudyState:
        self._store.table(UserStudyState)[(state.user_id, state.scope_key)] = (
            state
        )
        return state

    async def delete_by_user(self, user_id) -> int:
        table = self._store.table(UserStudyState)
        doomed = [
            pk for pk, row in table.items() if row.user_id == user_id
        ]
        for pk in doomed:
            del table[pk]
        return len(doomed)



class FakeFeedbackRepository(FakeEntityRepository[Feedback]):
    """Feedback (bảng feedbacks, V4) — mới nhất trước."""

    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, Feedback)

    def _newest(self, rows: list[Feedback]) -> list[Feedback]:
        return sorted(
            rows,
            key=lambda r: (r.created_at or _MIN_DT, r.id),
            reverse=True,
        )

    async def add(self, entity: Feedback) -> Feedback:
        # Áp giá trị mặc định phía server như Postgres (server_default):
        # status='new', created_at/updated_at=now — service không set.
        now = datetime.now(timezone.utc)
        if entity.status is None:
            entity.status = "new"
        if entity.created_at is None:
            entity.created_at = now
        if entity.updated_at is None:
            entity.updated_at = now
        return await super().add(entity)

    async def lock_create(self, user_id) -> None:
        # Fake một tiến trình: không có transaction song song thật.
        return None

    async def list_by_user(
        self, user_id, *, offset: int = 0, limit: int = 100
    ) -> list[Feedback]:
        rows = [r for r in self._rows() if r.user_id == user_id]
        return _page(self._newest(rows), offset=offset, limit=limit)

    async def list_by_status(
        self, status: str, *, offset: int = 0, limit: int = 100
    ) -> list[Feedback]:
        rows = [r for r in self._rows() if r.status == status]
        return _page(self._newest(rows), offset=offset, limit=limit)

    async def count_by_status(self, status: str) -> int:
        return len([r for r in self._rows() if r.status == status])

    async def list_filtered(
        self,
        *,
        status: str | None = None,
        type: str | None = None,
        user_id=None,
        page: str | None = None,
        context_type: str | None = None,
        context_id: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Feedback]:
        rows = [
            r
            for r in self._rows()
            if (status is None or r.status == status)
            and (type is None or r.type == type)
            and (user_id is None or r.user_id == user_id)
            and (page is None or getattr(r, "page", None) == page)
            and (context_type is None or getattr(r, "context_type", None) == context_type)
            and (context_id is None or getattr(r, "context_id", None) == context_id)
        ]
        return _page(self._newest(rows), offset=offset, limit=limit)


class FakeUserRepository(FakeEntityRepository[User]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, User)

    def _check_unique(self, entity: User, exclude: Any) -> None:
        for row in self._rows():
            if row is exclude or row.id == entity.id:
                continue
            if row.email == entity.email:
                raise ValueError("UNIQUE(email)")
            if (
                getattr(row, "username", None)
                and getattr(entity, "username", None)
                and row.username.lower() == entity.username.lower()
            ):
                raise ValueError("UNIQUE(username)")

    async def ranking(
        self, limit: int = 100, include_user_id=None
    ) -> list[dict]:
        from app.models import LearningProgress

        progress = list(
            self._store.table(LearningProgress).values()
        )
        rows = []
        for user in self._rows():
            if getattr(user, "is_deleted", False) is True:
                continue
            if getattr(user, "is_activated", True) is False:
                continue
            if user.id != include_user_id and (
                (user.username or "").startswith(("qa_", "kiemthu", "testuser", "kanji14"))
                or (user.email or "").endswith("@marubatsu.local")
            ):
                continue
            words_table = self._store.table(Word)
            mine = [
                r
                for r in progress
                if r.user_id == user.id
                and (
                    r.word_id is None
                    or (
                        words_table.get(r.word_id) is not None
                        and not words_table[r.word_id].is_deleted
                    )
                )
            ]
            rows.append(
                {
                    "user_id": user.id,
                    "username": user.username,
                    "name": user.name,
                    "avatar_url": getattr(user, "avatar_url", None),
                    "words": sum(
                        1
                        for r in mine
                        if r.mastery_level == "known"
                    ),
                    "times": sum(
                        r.reps or 0
                        for r in mine
                        if r.mastery_level == "known"
                    ),
                }
            )
        rows.sort(
            key=lambda r: (-r["words"], -r["times"], r["username"])
        )
        return rows[:limit]

    async def get_by_email(
        self,
        email: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> User | None:
        for row in self._rows():
            if row.email == email and _visible(
                row,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
            ):
                return row
        return None

    async def get_by_username(
        self,
        username: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> User | None:
        for row in self._rows():
            if (
                getattr(row, "username", None)
                and row.username.lower() == username.lower()
                and _visible(
                    row,
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            ):
                return row
        return None

    async def get_by_reset_token_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> User | None:
        for row in self._rows():
            if row.reset_password_token_hash == token_hash:
                return row
        return None

    async def list_admins_for_update(self) -> list[User]:
        return sorted(
            (r for r in self._rows()
             if r.role == "admin" and not r.is_deleted),
            key=lambda r: str(r.id),
        )

    async def hard_delete(self, entity: User) -> None:
        """Xóa hẳn user + các dòng FK đi theo — giống FK của Postgres:
        ``user_consents`` + ``refresh_tokens`` ON DELETE CASCADE,
        ``feedbacks.user_id`` ON DELETE SET NULL (nội dung còn lại,
        ẩn danh). Service không xóa tay 2 nhóm này nữa nên fake phải
        làm cascade này, không thì test fake lệch với Postgres thật
        (xóa user xong bằng chứng đồng ý / feedback vẫn còn trỏ tới
        user đã mất)."""
        user_id = entity.id
        await super().hard_delete(entity)
        for model in (UserConsent, RefreshToken):
            table = self._store.table(model)
            for key in [
                k for k, row in table.items() if row.user_id == user_id
            ]:
                del table[key]
        for row in self._store.table(Feedback).values():
            if row.user_id == user_id:
                row.user_id = None


class FakeUserConsentRepository(FakeEntityRepository[UserConsent]):
    """Bằng chứng đồng ý khi đăng ký — không có cột cờ."""

    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, UserConsent)

    async def list_by_user(
        self,
        user_id,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[UserConsent]:
        rows = [
            r for r in self._sorted(self._rows()) if r.user_id == user_id
        ]
        return _page(rows, offset=offset, limit=limit)

    async def delete_by_user(self, user_id) -> int:
        table = self._store.table(UserConsent)
        doomed = [
            pk for pk, row in table.items() if row.user_id == user_id
        ]
        for pk in doomed:
            del table[pk]
        return len(doomed)


class FakeRefreshTokenRepository(FakeEntityRepository[RefreshToken]):
    def __init__(self, store: FakeStore) -> None:
        super().__init__(store, RefreshToken)

    def _check_unique(self, entity: RefreshToken, exclude: Any) -> None:
        for row in self._rows():
            if row is exclude or row.id == entity.id:
                continue
            if row.token_hash == entity.token_hash:
                raise ValueError("UNIQUE(token_hash)")

    async def get_by_token_hash(
        self, token_hash: str
    ) -> RefreshToken | None:
        for row in self._rows():
            if row.token_hash == token_hash:
                return row
        return None

    async def get_by_previous_token_hash(
        self, token_hash: str
    ) -> RefreshToken | None:
        for row in self._rows():
            if token_hash in (
                row.previous_token_hash,
                getattr(row, "previous2_token_hash", None),
                getattr(row, "previous3_token_hash", None),
            ):
                return row
        return None

    async def _with_user(self, row):
        if row is None:
            return None
        user = None
        for candidate in self._store.table(User).values():
            if candidate.id == row.user_id and not candidate.is_deleted:
                user = candidate
                break
        return (row, user)

    async def get_by_token_hash_with_user(self, token_hash: str):
        return await self._with_user(
            await self.get_by_token_hash(token_hash)
        )

    async def get_by_previous_token_hash_with_user(
        self, token_hash: str
    ):
        return await self._with_user(
            await self.get_by_previous_token_hash(token_hash)
        )


    async def list_by_user(
        self,
        user_id,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[RefreshToken]:
        rows = [
            r for r in self._sorted(self._rows()) if r.user_id == user_id
        ]
        return _page(rows, offset=offset, limit=limit)

    async def delete_by_user(self, user_id) -> int:
        table = self._store.table(RefreshToken)
        doomed = [
            pk for pk, row in table.items() if row.user_id == user_id
        ]
        for pk in doomed:
            del table[pk]
        return len(doomed)
