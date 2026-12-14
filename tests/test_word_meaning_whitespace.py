"""Nghĩa từ toàn khoảng trắng / thừa khoảng trắng hai đầu.

Exact-sequence: tạo từ tự tạo nghĩa toàn khoảng trắng, sửa từ tự
tạo nghĩa có khoảng trắng hai đầu, Admin sửa Kho nghĩa toàn khoảng
trắng. written_form/reading đã strip và sync custom meaning đã
strip về None, nhưng đường tạo/sửa từ ghi meaning nguyên văn nên
nghĩa trắng lọt vào catalog/thẻ học. Sau sửa meaning phải strip,
trống -> None, khoảng trắng bên trong giữ nguyên.
"""

from __future__ import annotations

from tests.world import USER1, run, seed_basic


def test_create_custom_word_whitespace_meaning_becomes_none():
    w = seed_basic()
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="  \t\n ",
        )
    )
    assert result.custom_word is not None
    assert result.custom_word.meaning is None


def test_update_custom_word_meaning_stripped_inner_kept():
    w = seed_basic()
    created = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn bè",
        )
    )
    updated = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=created.custom_word.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="  bạn  thân  ",
        )
    )
    assert updated.custom_word.meaning == "bạn  thân"


def test_admin_update_kho_word_whitespace_meaning_becomes_none():
    w = seed_basic()
    word = w.w_takai
    updated = run(
        w.words_svc.update_kho_word(
            word_id=word.id,
            written_form=word.written_form,
            reading=word.reading,
            meaning="   ",
            is_admin=True,
        )
    )
    assert updated.meaning is None


def test_admin_update_kho_word_meaning_stripped():
    w = seed_basic()
    word = w.w_takai
    updated = run(
        w.words_svc.update_kho_word(
            word_id=word.id,
            written_form=word.written_form,
            reading=word.reading,
            meaning="  cao  ",
            is_admin=True,
        )
    )
    assert updated.meaning == "cao"
