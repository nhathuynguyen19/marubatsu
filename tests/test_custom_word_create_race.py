"""Regression race tạo từ tự tạo: thua race không thành 500.

Cùng lớp bug race đăng ký/Admin tạo tài khoản #943/#944
(16/12/2026): ``create_custom_word`` kiểm trùng cặp trước rồi
``add()`` mà không bọc ``IntegrityError``. Bấm đúp / hai máy cùng
thêm một cặp (user_id, written_form, reading) thì insert thua race
ném IntegrityError thô -> 500, thay vì kết quả trùng như đường
kiểm trước: cùng bài ``blocked``, khác bài ``duplicate_custom``,
trùng Kho khác bài ``linked`` đúng 1 dòng.

Test mô phỏng race không cần Postgres (CI chưa gắn pgserver):
kiểm trước thấy trống, tới add() thì "người thắng" đã commit dòng
trùng và add() ném IntegrityError đúng constraint thật.
"""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError

from app.models import CustomWord
from tests.world import USER1, run, seed_basic


def _race_add(w, *, lesson, written_form, reading, word_id=None):
    winner = CustomWord(
        id=uuid.uuid4(),
        user_id=USER1,
        lesson_id=lesson.id,
        written_form=written_form,
        reading=reading,
        meaning="nghĩa người thắng",
        word_id=word_id,
    )

    async def add(entity):
        w.put(winner)
        orig = Exception(
            "duplicate key value violates unique constraint "
            '"uq_custom_words_user_pair"'
        )
        orig.constraint_name = "uq_custom_words_user_pair"  # type: ignore[attr-defined]
        raise IntegrityError(
            "INSERT INTO custom_words (user_id, written_form, "
            "reading) VALUES ($1, $2, $3)",
            {},
            orig,
        )

    w.custom_words.add = add
    return winner


def _create(w, lesson, written_form="ねこ", reading="ねこ"):
    return run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=lesson.id,
            written_form=written_form,
            reading=reading,
            meaning="mèo",
        )
    )


def test_create_race_same_lesson_returns_blocked_winner():
    w = seed_basic()
    winner = _race_add(
        w, lesson=w.lesson_a1_l1,
        written_form="ねこ", reading="ねこ",
    )
    result = _create(w, w.lesson_a1_l1)
    assert result.kind == "blocked"
    assert result.custom_word.id == winner.id
    rows = run(w.words_svc.list_custom_words(USER1))
    assert [r.id for r in rows] == [winner.id]


def test_create_race_other_lesson_returns_duplicate_custom():
    w = seed_basic()
    winner = _race_add(
        w, lesson=w.lesson_a1_l1,
        written_form="ねこ", reading="ねこ",
    )
    result = _create(w, w.lesson_a1_l2)
    assert result.kind == "duplicate_custom"
    assert result.duplicate.old_custom_word.id == winner.id
    rows = run(w.words_svc.list_custom_words(USER1))
    assert [r.id for r in rows] == [winner.id]


def test_create_race_kho_link_returns_linked_single_row():
    w = seed_basic()
    # Trùng Kho 高い (gốc L2), thêm ở L1: người thắng đã tạo dòng
    # link riêng; thua race phải trả linked đúng dòng đó, không 500
    # và không tạo dòng thứ hai.
    winner = _race_add(
        w, lesson=w.lesson_a1_l1,
        written_form="高い", reading="たかい",
        word_id=w.w_takai.id,
    )
    result = _create(w, w.lesson_a1_l1, "高い", "たかい")
    assert result.kind == "linked"
    assert result.custom_word.id == winner.id
    assert result.word.id == w.w_takai.id
    rows = run(w.words_svc.list_custom_words(USER1))
    assert [r.id for r in rows] == [winner.id]
