"""Regression race sửa từ Kho thành trùng mặt chữ: không thành 500.

Cùng lớp bug race IntegrityError #943-#953 (16/12/2026):
``update_kho_word`` kiểm trùng ``written_form`` trước rồi mới ghi,
cặp ``(written_form, reading)`` có unique
``uq_words_written_reading``. Hai Admin/bấm đúp cùng sửa hai từ
khác nhau thành cùng một cặp (hoặc sửa trùng từ người khác vừa
đổi sang) đều qua kiểm trước, người thua ném IntegrityError thô
-> 500, thay vì ``ValidationError`` trùng Kho như đường kiểm
trước. Thua race phải giữ nguyên từ của mình, không để object
đã mutate dở thành bản mới.

Mô phỏng race không cần Postgres: kiểm trước thấy trống, tới
update() thì "người thắng" đã commit và ném IntegrityError đúng
constraint thật.
"""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from app.services.errors import ValidationError
from tests.world import run, seed_basic

TARGET = {
    "written_form": "新しい",
    "reading": "あたらしい",
    "meaning": "mới",
}


def _integrity_error():
    orig = Exception(
        "duplicate key value violates unique constraint "
        '"uq_words_written_reading"'
    )
    orig.constraint_name = "uq_words_written_reading"
    return IntegrityError(
        "UPDATE words SET written_form=$1, reading=$2", {}, orig
    )


def _race_update(w, winner=None):
    orig_update = w.words.update
    calls = {"n": 0}

    async def update(entity):
        calls["n"] += 1
        if winner is not None and calls["n"] == 1:
            w.put(winner)
        raise _integrity_error()

    w.words.update = update
    return calls


def test_update_kho_word_race_winner_validation_and_unchanged():
    w = seed_basic()
    winner = w.word(
        w.lesson_a1_l2, "新しい", "あたらしい", "mới (người thắng)"
    )
    # Người thắng chưa "commit" lúc kiểm trước: gỡ khỏi store,
    # _race_update mới put lại đúng lúc update() thua race.
    del w.store.table(type(winner))[winner.id]
    calls = _race_update(w, winner)
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.update_kho_word(
                word_id=w.w_akarui.id, is_admin=True, **TARGET
            )
        )
    assert exc.value.reason == "word_duplicate_kho"
    assert calls["n"] == 1
    # Từ của mình giữ nguyên bản cũ, không mutate dở.
    assert w.w_akarui.written_form == "あかるい"
    assert w.w_akarui.reading == "あかるい"
    assert w.w_akarui.meaning == "sáng, tươi sáng"


def test_update_kho_word_race_deleted_winner_validation():
    w = seed_basic()
    winner = w.word(
        w.lesson_a1_l2, "新しい", "あたらしい", "mới (đã xóa mềm)"
    )
    winner.is_deleted = True
    del w.store.table(type(winner))[winner.id]
    _race_update(w, winner)
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.update_kho_word(
                word_id=w.w_akarui.id, is_admin=True, **TARGET
            )
        )
    assert exc.value.reason == "word_duplicate_kho"
    assert "khôi phục bản cũ" in str(exc.value)
    assert w.w_akarui.written_form == "あかるい"


def test_update_kho_word_persistent_integrity_reraises():
    w = seed_basic()
    calls = _race_update(w)  # không có người thắng, lỗi dai dẳng
    with pytest.raises(IntegrityError):
        run(
            w.words_svc.update_kho_word(
                word_id=w.w_akarui.id, is_admin=True, **TARGET
            )
        )
    # Thử lại đúng một lần rồi ném tiếp, không lặp vô hạn và
    # không tưởng đã sửa xong vì object mutate dở.
    assert calls["n"] == 2
    assert w.w_akarui.written_form == "あかるい"
    assert w.w_akarui.meaning == "sáng, tươi sáng"
