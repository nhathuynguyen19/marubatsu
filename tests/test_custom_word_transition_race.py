"""Regression race chuyển trạng thái từ tự tạo.

Cùng lớp bug race #943-#985 (16/12/2026): ``soft_delete`` /
``restore`` / ``hard_delete`` custom word đọc dòng không khóa rồi
kiểm trạng thái trên bản chụp cũ. Bấm đúp xóa mềm song song cả
hai cùng qua (edited_at ghi đè, delta churn hai lần); khôi phục
chạy đua xóa hẳn ghi lên dòng người thắng đã xóa thành lỗi 500
thay vì NotFound như đường tuần tự; xóa hẳn hai lượt song song
cả hai cùng "thành công".

Mô phỏng race không cần Postgres: đọc không khóa trả bản chụp
cũ, đọc có khóa (for_update) áp trạng thái người thắng đã
commit rồi mới trả dòng.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone

import pytest

from app.services.errors import NotFoundError
from tests.world import USER1, run, seed_basic

WINNER_TIME = datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc)


def _arm_winner(w, row, apply_winner):
    """Đọc khóa = chờ người thắng commit; đọc thường = bản chụp cũ."""
    stale = copy.copy(row)
    orig_get = w.custom_words.get_by_id
    orig_includes = w.custom_words.get_by_id_with_includes
    state = {"applied": False, "locks": 0}

    def _apply_once():
        if not state["applied"]:
            state["applied"] = True
            apply_winner()

    async def get_by_id(entity_id, **kwargs):
        if entity_id != row.id:
            return await orig_get(entity_id, **kwargs)
        if kwargs.get("for_update"):
            state["locks"] += 1
            _apply_once()
            return await orig_get(entity_id, **kwargs)
        return copy.copy(stale)

    async def get_by_id_with_includes(entity_id, *rels, **kwargs):
        if entity_id != row.id:
            return await orig_includes(entity_id, *rels, **kwargs)
        if kwargs.get("for_update"):
            state["locks"] += 1
            _apply_once()
            return await orig_includes(entity_id, *rels, **kwargs)
        snap = copy.copy(stale)
        snap.progress_rows = list(
            getattr(stale, "progress_rows", None) or [])
        return snap

    w.custom_words.get_by_id = get_by_id
    w.custom_words.get_by_id_with_includes = get_by_id_with_includes
    return state


def _custom(w):
    return w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè")


def test_soft_delete_race_loser_not_found():
    w = seed_basic()
    custom = _custom(w)

    def winner():
        custom.is_deleted = True
        custom.edited_at = WINNER_TIME

    state = _arm_winner(w, custom, winner)
    with pytest.raises(NotFoundError):
        run(w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=custom.id))
    assert custom.is_deleted is True
    assert custom.edited_at == WINNER_TIME
    assert state["locks"] >= 1


def test_restore_race_loser_hard_deleted_not_found():
    w = seed_basic()
    custom = _custom(w)
    custom.is_deleted = True

    def winner():
        w.store.table(type(custom)).pop(custom.id, None)

    state = _arm_winner(w, custom, winner)
    with pytest.raises(NotFoundError):
        run(w.words_svc.restore_custom_word(
            user_id=USER1, custom_word_id=custom.id))
    assert custom.id not in w.store.table(type(custom))
    assert state["locks"] >= 1


def test_hard_delete_race_loser_not_found():
    w = seed_basic()
    custom = _custom(w)
    progress = w.progress_row(USER1, custom_word=custom)
    custom.progress_rows = [progress]

    def winner():
        w.store.table(type(progress)).pop(
            w.store.pk(progress), None)
        w.store.table(type(custom)).pop(custom.id, None)

    state = _arm_winner(w, custom, winner)
    with pytest.raises(NotFoundError):
        run(w.words_svc.hard_delete_custom_word(
            user_id=USER1, custom_word_id=custom.id))
    assert state["locks"] >= 1


def test_soft_delete_restore_normal_still_works():
    w = seed_basic()
    custom = _custom(w)
    row = run(w.words_svc.soft_delete_custom_word(
        user_id=USER1, custom_word_id=custom.id))
    assert row.is_deleted is True
    restored = run(w.words_svc.restore_custom_word(
        user_id=USER1, custom_word_id=custom.id))
    assert restored.kind == "restored"
    assert restored.custom_word.is_deleted is False
