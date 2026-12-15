"""Nghia tu chua ky tu dinh dang vo hinh/bidi (category Cf).

Exact-sequence: tao tu tu tao nghia chua U+200B, nghia toan Cf,
sua tu tu tao nghia chua U+202E, Admin sua Kho nghia chua U+FEFF,
sync push custom nghia chua Cf. Cap tu da chan Cf (#866) va nghia
da strip/NFC (#802/#844), nhung nghia ghi nguyen van Cf: nghia toan
zero-width qua kiem trong hien the trong, bidi override dao chieu
hien thi nghia. Duong truc tiep phai chan truoc mutation; sync thi
loai Cf khoi nghia (toan Cf -> None) ma khong bo item/anh xa tien do.
"""

from __future__ import annotations

import unicodedata
import uuid

import pytest

from app.services.errors import ValidationError
from app.services.sync import CustomWordPushItem
from tests.world import USER1, run, seed_basic, utc

ZWSP = "\u200b"
BOM = "\ufeff"
BIDI = "\u202e"
ISOLATE = "\u2066"


def test_create_custom_word_zwsp_meaning_rejected():
    assert unicodedata.category(ZWSP) == "Cf"
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.create_custom_word(
                user_id=USER1,
                lesson_id=w.lesson_a1_l1.id,
                written_form="ともだち",
                reading="ともだち",
                meaning=f"bạn{ZWSP}thân",
            )
        )
    assert exc.value.reason == "meaning_format_chars"


def test_create_custom_word_all_cf_meaning_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.create_custom_word(
                user_id=USER1,
                lesson_id=w.lesson_a1_l1.id,
                written_form="ともだち",
                reading="ともだち",
                meaning=f"{ZWSP}{BOM}",
            )
        )
    assert exc.value.reason == "meaning_format_chars"


def test_update_custom_word_bidi_meaning_rejected_keeps_old():
    assert unicodedata.category(BIDI) == "Cf"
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
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.update_custom_word(
                user_id=USER1,
                custom_word_id=created.custom_word.id,
                written_form="ともだち",
                reading="ともだち",
                meaning=f"{BIDI}bạn thân",
            )
        )
    assert exc.value.reason == "meaning_format_chars"
    assert created.custom_word.meaning == "bạn bè"


def test_admin_update_kho_bom_meaning_rejected_keeps_old():
    assert unicodedata.category(BOM) == "Cf"
    w = seed_basic()
    word = w.w_takai
    old = word.meaning
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.update_kho_word(
                word_id=word.id,
                written_form=word.written_form,
                reading=word.reading,
                meaning=f"{BOM}đắt",
                is_admin=True,
            )
        )
    assert exc.value.reason == "meaning_format_chars"
    assert word.meaning == old


def test_sync_push_custom_cf_meaning_stripped_item_kept():
    assert unicodedata.category(ISOLATE) == "Cf"
    w = seed_basic()
    out = run(w.sync.push(
        user_id=USER1,
        progress=[],
        states=[],
        custom_words=[CustomWordPushItem(
            client_id=uuid.uuid4(), lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち", reading="ともだち",
            meaning=f" bạn{ISOLATE} thân ",
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    assert [c.meaning for c in out.custom_words] == ["bạn thân"]


def test_sync_push_custom_all_cf_meaning_becomes_none():
    w = seed_basic()
    out = run(w.sync.push(
        user_id=USER1,
        progress=[],
        states=[],
        custom_words=[CustomWordPushItem(
            client_id=uuid.uuid4(), lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち", reading="ともだち",
            meaning=f"{ZWSP}{BIDI}",
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    assert [c.meaning for c in out.custom_words] == [None]


def test_clean_meaning_still_accepted():
    w = seed_basic()
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn thân 😀",
        )
    )
    assert result.custom_word.meaning == "bạn thân 😀"
