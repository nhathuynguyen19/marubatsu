"""Enum lua chon trung tu tu tao chua strip/khong Literal o schema.

Exact-sequence: client gui lai kem custom_duplicate_choice=" keep "
qua CustomWordIn roi chuyen sang service nhu router. Truoc sua schema
khai str tu do, service so =="keep" nen " keep " (va moi chuoi rac
khac None) roi xuong nhanh replace: doi nghia dong cu nguoc lua chon
giu; meaning_choice=" new "/rac bi hieu thanh "old" am tham. Sau sua
Literal + strip nhu enum #835: thua khoang trang hai dau thanh
canonical, tuy chon toan khoang trang -> None (chua chon), sai that
bi chan 422 truoc mutation.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import CustomWordIn, CustomWordUpdateIn
from tests.world import USER1, run, seed_basic


def _body(w, **over):
    data = {
        "lesson_id": w.lesson_a1_l2.id,
        "written_form": "ともだち",
        "reading": "ともだち",
        "meaning": "bạn mới",
    }
    data.update(over)
    return CustomWordIn(**data)


def test_padded_keep_strips_and_keeps_like_router():
    w = seed_basic()
    old = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    body = _body(w, custom_duplicate_choice=" keep ")
    assert body.custom_duplicate_choice == "keep"
    result = run(w.words_svc.create_custom_word(
        user_id=USER1,
        lesson_id=body.lesson_id,
        written_form=body.written_form,
        reading=body.reading,
        meaning=body.meaning,
        custom_duplicate_choice=body.custom_duplicate_choice,
        meaning_choice=body.meaning_choice,
    ))
    assert result.kind == "kept_custom"
    assert result.custom_word.id == old.id
    assert result.custom_word.meaning == "bạn cũ"


def test_padded_replace_and_meaning_choice_strip():
    w = seed_basic()
    w.custom_word(USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ")
    body = _body(
        w,
        custom_duplicate_choice="\treplace\n",
        meaning_choice=" old ",
    )
    assert body.custom_duplicate_choice == "replace"
    assert body.meaning_choice == "old"
    result = run(w.words_svc.create_custom_word(
        user_id=USER1,
        lesson_id=body.lesson_id,
        written_form=body.written_form,
        reading=body.reading,
        meaning=body.meaning,
        custom_duplicate_choice=body.custom_duplicate_choice,
        meaning_choice=body.meaning_choice,
    ))
    assert result.kind == "replaced_custom"
    assert result.custom_word.meaning == "bạn cũ"


def test_blank_optional_choice_is_none_and_defaults_hold():
    w = seed_basic()
    body = _body(w, custom_duplicate_choice="   ")
    assert body.custom_duplicate_choice is None
    assert body.meaning_choice == "new"
    upd = CustomWordUpdateIn(
        written_form="ともだち",
        reading="ともだち",
        custom_duplicate_choice=" keep　",
        meaning_choice="new",
    )
    assert upd.custom_duplicate_choice == "keep"


def test_invalid_choices_rejected_before_service():
    w = seed_basic()
    for over in (
        {"custom_duplicate_choice": "xyz"},
        {"custom_duplicate_choice": "KEEP"},
        {"custom_duplicate_choice": "ke ep"},
        {"custom_duplicate_choice": "ｋeep"},
        {"custom_duplicate_choice": "keep​"},
        {"meaning_choice": "xyz"},
        {"meaning_choice": "NEW"},
        {"meaning_choice": "   "},
        {"meaning_choice": None},
    ):
        with pytest.raises(ValidationError):
            _body(w, **over)
