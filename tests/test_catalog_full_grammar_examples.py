"""Regression /catalog/full mất examples_list/source_title (14/12/2026).

Exact-sequence lỗi thật: nạp 38 điểm A2-2 xong, DB và
``GET /catalog/grammar`` đủ meaning/examples/source 320/320 nhưng
``GET /catalog/full`` trả ``examples_list=[]`` và thiếu
``source_title`` cho cả 320/320. Nguyên nhân: ``list_by_course``
eager-load quan hệ V28, còn ``list()`` chung (catalog full/delta,
sync full, RAM preload/reload) không eager-load; property trên model
nuốt lỗi lazy-load async/detached thành ``[]``/``None``.

Test khóa cả 3 đường đọc chung của repository Postgres:
``list`` + ``get_by_id`` + ``get_many_by_ids`` phải nạp examples,
source, tags, relations, foundations giống ``list_by_course``.
"""

from __future__ import annotations

import asyncio
import tempfile
import uuid
from datetime import datetime, timezone

import pytest

from app.repositories.postgres.content import (
    PostgresGrammarPointRepository,
)
from app.schemas import GrammarPointOut, PublicCatalogOut


class _ScalarResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None


class _RecordingSession:
    """Session giả chỉ ghi statement; query foundations trả rỗng."""

    def __init__(self, rows):
        self.rows = rows
        self.statements = []

    async def execute(self, stmt):
        self.statements.append(stmt)
        # Query đầu là grammar_points; query sau là foundations.
        if len(self.statements) == 1:
            return _ScalarResult(self.rows)
        return _ScalarResult([])


def _option_paths(stmt) -> set[str]:
    paths = set()
    for option in stmt._with_options:
        path = getattr(option, "path", None)
        if path is not None:
            paths.add(str(path))
    return paths


@pytest.mark.parametrize(
    "method,args,kwargs",
    [
        ("list", (), {"only_public": True}),
        ("get_by_id", ("g-test",), {"only_public": True}),
        ("get_many_by_ids", (["g-test"],), {"only_public": True}),
        ("list_by_canonical", ("g-canonical",), {}),
    ],
)
def test_grammar_repository_common_reads_eager_load_v28(
    method, args, kwargs
):
    # CI không có pgserver vẫn khóa hợp đồng eager-load: statement
    # đầu tiên phải mang đủ 4 quan hệ V28, không chỉ list_by_course.
    point = type("Point", (), {"id": "g-test"})()
    session = _RecordingSession([point])
    repo = PostgresGrammarPointRepository(session)

    result = asyncio.run(getattr(repo, method)(*args, **kwargs))

    if method == "get_by_id":
        assert result is point
    else:
        assert result == [point]
    paths = _option_paths(session.statements[0])
    joined = " ".join(paths)
    for relation in ("example_rows", "tag_links", "relation_rows", "source"):
        assert relation in joined, (method, paths)
    # Foundations là bảng nối riêng: phải có query attach thứ hai và
    # thuộc tính tạm phải được gắn (rỗng thật, không phải chưa nạp).
    assert len(session.statements) == 2
    assert point._foundation_ids == []


@pytest.fixture(scope="module")
def pg_uri():
    pgserver = pytest.importorskip("pgserver")

    tmp = tempfile.mkdtemp(prefix="marubatsu-grammar-full-")
    server = pgserver.get_server(tmp, cleanup_mode="delete")
    uri = server.get_uri()
    yield uri.replace("postgresql://", "postgresql+asyncpg://", 1)
    server.cleanup()


def test_catalog_full_grammar_examples_exact_sequence_postgres(pg_uri):
    asyncio.run(_run_postgres(pg_uri))


async def _run_postgres(pg_uri):
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.models import (
        Base,
        Course,
        FoundationGrammarPoint,
        GrammarExample,
        GrammarFoundation,
        GrammarPoint,
        GrammarPointRelation,
        GrammarPointTag,
        GrammarSource,
        GrammarTag,
        Lesson,
    )

    engine = create_async_engine(pg_uri)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        course_id = uuid.uuid4()
        lesson_id = uuid.uuid4()
        source_id = uuid.uuid4()
        tag_id = uuid.uuid4()
        foundation_id = uuid.uuid4()
        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        async with maker() as session:
            session.add_all([
                Course(id=course_id, code="A2-2", name="A2-2"),
                Lesson(
                    id=lesson_id,
                    course_id=course_id,
                    name="L13 Katsudoo",
                    lesson_number=13,
                    book_type="Katsudoo",
                ),
                GrammarSource(
                    id=source_id,
                    title="Nguồn gốc dữ liệu (www.marugoto-online.jp)",
                ),
                GrammarTag(id=tag_id, name="mức độ", slug="muc-do"),
                GrammarFoundation(
                    id=foundation_id,
                    topic="thể thường",
                    content="nền",
                ),
            ])
            await session.flush()
            points = []
            for index, title in enumerate(("2039-1 — すぎます", "69-1 — すきです")):
                point = GrammarPoint(
                    id=f"g-{uuid.uuid4()}",
                    lesson_id=lesson_id,
                    course_id=course_id,
                    title=title,
                    pattern=title,
                    usage="cách dùng",
                    examples=["câu cũ trong JSONB"],
                    meaning_vi=f"nghĩa {index}",
                    source_id=source_id,
                    edited_at=now,
                    is_public=True,
                )
                points.append(point)
                session.add(point)
            await session.flush()
            session.add_all([
                GrammarExample(
                    id=uuid.uuid4(),
                    grammar_point_id=points[0].id,
                    sentence_jp="つかれすぎます。",
                    meaning_vi="Mệt quá mức.",
                    sort_order=0,
                    edited_at=now,
                ),
                GrammarExample(
                    id=uuid.uuid4(),
                    grammar_point_id=points[1].id,
                    sentence_jp="にくが すきです。",
                    meaning_vi="Tôi thích thịt.",
                    sort_order=0,
                    edited_at=now,
                ),
                GrammarPointTag(
                    grammar_point_id=points[0].id,
                    grammar_tag_id=tag_id,
                ),
                GrammarPointRelation(
                    grammar_point_id=points[0].id,
                    related_point_id=points[1].id,
                ),
                FoundationGrammarPoint(
                    foundation_id=foundation_id,
                    grammar_point_id=points[0].id,
                ),
            ])
            await session.commit()
            point_ids = [point.id for point in points]

        # Session mới + expunge/close trước serialize: mô phỏng RAM
        # cache giữ ORM sau preload rồi /catalog/full mới serialize.
        async with maker() as session:
            repo = PostgresGrammarPointRepository(session)
            rows = await repo.list(only_public=True, limit=500)
            session.expunge_all()
        payload = PublicCatalogOut(grammar_points=rows).model_dump(
            mode="json", exclude_none=True
        )
        grammar = payload["grammar_points"]
        assert len(grammar) == 2
        assert all(row["meaning_vi"] for row in grammar)
        assert all(row["examples_list"] for row in grammar)
        assert all(row["source_title"] for row in grammar)
        first = next(row for row in grammar if row["id"] == point_ids[0])
        assert first["examples_list"][0]["sentence_jp"] == "つかれすぎます。"
        assert first["examples_list"][0]["meaning_vi"] == "Mệt quá mức."
        assert first["tags"] == ["mức độ"]
        assert first["relation_ids"] == [point_ids[1]]
        assert first["foundation_ids"] == [str(foundation_id)]

        # Hai đường đọc chung còn lại cũng không được mất extras.
        async with maker() as session:
            repo = PostgresGrammarPointRepository(session)
            one = await repo.get_by_id(point_ids[0], only_public=True)
            many = await repo.get_many_by_ids(
                point_ids, only_public=True
            )
            session.expunge_all()
        assert GrammarPointOut.model_validate(one).examples_list
        assert GrammarPointOut.model_validate(one).source_title
        assert all(
            GrammarPointOut.model_validate(row).examples_list
            for row in many
        )
    finally:
        await engine.dispose()
