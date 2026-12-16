"""Regression race chuyển trạng thái từ Kho.

Cùng lớp bug race #943-#987 (16/12/2026): ``soft_delete_word`` /
``restore_word`` / ``delete_word_from_kho`` đọc dòng không khóa
rồi kiểm trạng thái trên bản chụp cũ. Bấm đúp xóa mềm song song
cả hai cùng qua (edited_at ghi đè, delta churn hai lần); khôi
phục chạy đua xóa hẳn ghi lên dòng người thắng đã xóa thành lỗi
500 thay vì NotFound như đường tuần tự; xóa hẳn hai lượt song
song cả hai cùng "thành công" (impact/audit hai lần).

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

WINNER_TIME = datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc)


def _arm_winner(w, row, apply_winner):
    """Đọc khóa = chờ người thắng commit; đọc thường = bản chụp cũ."""
    stale = copy.copy(row)
    orig_get = w.words.get_by_id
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

    w.words.get_by_id = get_by_id
    return state


def test_soft_delete_race_loser_not_found():
    w = seed_basic()
    word = w.w_takai

    def winner():
        word.is_deleted = True
        word.edited_at = WINNER_TIME

    state = _arm_winner(w, word, winner)
    with pytest.raises(NotFoundError):
        run(w.words_svc.soft_delete_word(
            word_id=word.id, is_admin=True))
    assert word.is_deleted is True
    assert word.edited_at == WINNER_TIME
    assert state["locks"] >= 1


def test_restore_race_loser_hard_deleted_not_found():
    w = seed_basic()
    word = w.w_takai
    word.is_deleted = True

    def winner():
        w.store.table(type(word)).pop(word.id, None)

    state = _arm_winner(w, word, winner)
    with pytest.raises(NotFoundError):
        run(w.words_svc.restore_word(word_id=word.id, is_admin=True))
    assert word.id not in w.store.table(type(word))
    assert state["locks"] >= 1


def test_hard_delete_race_loser_not_found():
    w = seed_basic()
    word = w.w_takai

    def winner():
        w.store.table(type(word)).pop(word.id, None)

    state = _arm_winner(w, word, winner)
    with pytest.raises(NotFoundError):
        run(w.words_svc.delete_word_from_kho(
            word_id=word.id, is_admin=True))
    assert state["locks"] >= 1


def test_soft_delete_then_restore_normal_still_works():
    w = seed_basic()
    word = w.w_takai
    run(w.words_svc.soft_delete_word(word_id=word.id, is_admin=True))
    assert word.is_deleted is True
    restored = run(w.words_svc.restore_word(
        word_id=word.id, is_admin=True))
    assert restored.is_deleted is False
