"""Regression race khôi phục/convert từ Kho chèn occurrence: không 500.

Cùng lớp bug race IntegrityError #943-#957 (16/12/2026):
``restore_word`` và ``convert_custom_words_matching_kho_word`` chưa
bọc retry như ``update_kho_word``. Cả hai đều chạy
``_convert_matching`` -> ``_convert_custom_to_link`` kiểm occurrence
``(lesson_id, word_id)`` trước rồi insert, unique
``uq_word_occurrences_lesson_word`` là chốt cuối. Người dùng khác
vừa thêm cùng từ vào cùng bài (occurrence người thắng) hoặc hai
Admin khôi phục/convert song song thì người thua ném IntegrityError
thô -> 500, thay vì thử lại một lần thấy occurrence người thắng và
hoàn tất convert như đường thường.

Mô phỏng race không cần Postgres: kiểm trước thấy trống, tới
``occurrences.add`` thì "người thắng" đã commit occurrence và ném
IntegrityError đúng constraint thật.
"""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from tests.world import USER1, run, seed_basic


def _integrity_error():
    orig = Exception(
        "duplicate key value violates unique constraint "
        '"uq_word_occurrences_lesson_word"'
    )
    orig.constraint_name = "uq_word_occurrences_lesson_word"
    return IntegrityError(
        "INSERT INTO word_occurrences (lesson_id, word_id) "
        "VALUES ($1, $2)",
        {},
        orig,
    )


def _race_occurrence_add(w, winner_lesson=None):
    orig_add = w.occurrences.add
    calls = {"n": 0}

    async def add(entity):
        calls["n"] += 1
        if winner_lesson is not None and calls["n"] == 1:
            # Người thắng commit occurrence cùng (lesson, word)
            # đúng lúc mình insert thua race.
            w.occurrence(winner_lesson, w.w_akarui)
        raise _integrity_error()

    w.occurrences.add = add
    return calls


def _occurrences_at(w, lesson):
    return [
        r
        for r in w.store.table(type(w.occ_origin)).values()
        if r.lesson_id == lesson.id and r.word_id == w.w_akarui.id
    ]


def test_restore_word_occurrence_race_retries_and_converts():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a2_4_l1, "あかるい", "あかるい", "sáng (tự tạo)"
    )
    run(w.words_svc.soft_delete_word(word_id=w.w_akarui.id, is_admin=True))
    calls = _race_occurrence_add(w, winner_lesson=w.lesson_a2_4_l1)
    restored = run(
        w.words_svc.restore_word(word_id=w.w_akarui.id, is_admin=True)
    )
    assert restored.is_deleted is False
    # Thử lại thấy occurrence người thắng, convert hoàn tất:
    # custom mất, đúng một occurrence ở bài của custom.
    assert run(w.custom_words.get_by_id(custom.id)) is None
    assert len(_occurrences_at(w, w.lesson_a2_4_l1)) == 1
    assert calls["n"] == 1


def test_convert_matching_occurrence_race_retries_and_links():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a2_4_l1, "あかるい", "あかるい", "sáng (tự tạo)"
    )
    calls = _race_occurrence_add(w, winner_lesson=w.lesson_a2_4_l1)
    results = run(
        w.words_svc.convert_custom_words_matching_kho_word(
            word_id=w.w_akarui.id, is_admin=True
        )
    )
    assert [r.kind for r in results] == ["linked"]
    assert run(w.custom_words.get_by_id(custom.id)) is None
    assert len(_occurrences_at(w, w.lesson_a2_4_l1)) == 1
    assert calls["n"] == 1


def test_convert_matching_persistent_integrity_reraises():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a2_4_l1, "あかるい", "あかるい", "sáng (tự tạo)"
    )
    calls = _race_occurrence_add(w)  # không người thắng, lỗi dai dẳng
    with pytest.raises(IntegrityError):
        run(
            w.words_svc.convert_custom_words_matching_kho_word(
                word_id=w.w_akarui.id, is_admin=True
            )
        )
    # Thử lại đúng một lần rồi ném tiếp, không lặp vô hạn;
    # custom chưa bị xóa khi convert chưa xong.
    assert calls["n"] == 2
    assert run(w.custom_words.get_by_id(custom.id)) is not None
