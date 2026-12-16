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
