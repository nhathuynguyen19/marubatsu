"""Regression race xóa mềm ngữ pháp/kiến thức nền song song.

Cùng lớp bug race #943-#989 (16/12/2026):
``delete_grammar_point`` / ``delete_foundation`` đọc dòng không
khóa rồi kiểm trạng thái trên bản chụp cũ. Bấm đúp xóa mềm song
song cả hai cùng qua (edited_at ghi đè, delta churn + audit hai
lần) thay vì lượt thua nhận NotFound như đường tuần tự (xóa lại
dòng đã xóa mềm -> 404).

Mô phỏng race không cần Postgres: đọc không khóa trả bản chụp
cũ, đọc có khóa (for_update) áp trạng thái người thắng đã
commit rồi mới trả dòng.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone

import pytest

from app.services.errors import NotFoundError
from tests.world import run, seed_basic

WINNER_TIME = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)


def _arm_winner(repo, row):
    """Đọc khóa = chờ người thắng commit; đọc thường = bản chụp cũ."""
    stale = copy.copy(row)
    orig_get = repo.get_by_id
    state = {"applied": False, "locks": 0}

    async def get_by_id(entity_id, **kwargs):
        if entity_id != row.id:
            return await orig_get(entity_id, **kwargs)
        if kwargs.get("for_update"):
            state["locks"] += 1
            if not state["applied"]:
                state["applied"] = True
                row.is_deleted = True
                row.edited_at = WINNER_TIME
            return await orig_get(entity_id, **kwargs)
        return copy.copy(stale)

    repo.get_by_id = get_by_id
    return state


def test_delete_grammar_race_loser_not_found():
    w = seed_basic()
    point = w.grammar_point(w.lesson_a1_l1, "〜たい")
    state = _arm_winner(w.grammar_points, point)
    with pytest.raises(NotFoundError):
        run(w.catalog.delete_grammar_point(point.id))
    assert point.is_deleted is True
    assert point.edited_at == WINNER_TIME
    assert state["locks"] >= 1


def test_delete_foundation_race_loser_not_found():
    w = seed_basic()
    row = w.foundation()
    state = _arm_winner(w.foundations, row)
    with pytest.raises(NotFoundError):
        run(w.catalog.delete_foundation(
            foundation_id=row.id, is_admin=True))
    assert row.is_deleted is True
    assert row.edited_at == WINNER_TIME
    assert state["locks"] >= 1


def test_delete_grammar_foundation_normal_still_works():
    w = seed_basic()
    point = w.grammar_point(w.lesson_a1_l1, "〜たい")
    deleted = run(w.catalog.delete_grammar_point(point.id))
    assert deleted.is_deleted is True
    row = w.foundation()
    deleted_row = run(w.catalog.delete_foundation(
        foundation_id=row.id, is_admin=True))
    assert deleted_row.is_deleted is True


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
    def __init__(self, rows):
        self.rows = rows
        self.statements = []

    async def execute(self, stmt):
        self.statements.append(stmt)
        if len(self.statements) == 1:
            return _ScalarResult(self.rows)
        return _ScalarResult([])


def test_postgres_grammar_foundation_get_by_id_for_update_locks():
    # Tồn dư #990: service xóa gọi get_by_id(for_update=True) nhưng
    # override Postgres của ngữ pháp chưa nhận kw này -> TypeError
    # 500 trên DB thật (fake repository trong test trên che mất).
    # Kiến thức nền dùng get_by_id chung nên khóa sẵn; khóa cả hai
    # để hợp đồng không lệch lại.
    import asyncio
    import uuid

    from app.repositories.postgres.content import (
        PostgresGrammarFoundationRepository,
        PostgresGrammarPointRepository,
    )

    point = type("Point", (), {"id": "g-test"})()
    session = _RecordingSession([point])
    repo = PostgresGrammarPointRepository(session)
    result = asyncio.run(repo.get_by_id(
        "g-test", include_inactive=True, for_update=True))
    assert result is point
    stmt = session.statements[0]
    assert "FOR UPDATE" in str(stmt)
    assert stmt._execution_options.get("populate_existing") is True

    foundation_id = uuid.uuid4()
    row = type("Foundation", (), {"id": foundation_id})()
    session2 = _RecordingSession([row])
    repo2 = PostgresGrammarFoundationRepository(session2)
    result2 = asyncio.run(repo2.get_by_id(
        foundation_id, for_update=True))
    assert result2 is row
    stmt2 = session2.statements[0]
    assert "FOR UPDATE" in str(stmt2)
    assert stmt2._execution_options.get("populate_existing") is True


def test_postgres_grammar_get_by_id_without_for_update_no_lock():
    import asyncio

    from app.repositories.postgres.content import (
        PostgresGrammarPointRepository,
    )

    point = type("Point", (), {"id": "g-test"})()
    session = _RecordingSession([point])
    repo = PostgresGrammarPointRepository(session)
    assert asyncio.run(repo.get_by_id("g-test")) is point
    assert "FOR UPDATE" not in str(session.statements[0])
