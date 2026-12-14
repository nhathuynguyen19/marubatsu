"""Sync custom phai chuan hoa NFC cap written_form/reading.

Tao/sua tu tu tao va Admin sua Kho chuan hoa NFC + strip cap
(words.py), nhung sync push custom local chi strip: cung mot cap
gui dang NFD (ga = ka + dau dakuten ket hop tu may khac) va dang
NFC thanh hai dong custom trung nhau, unique theo cap chuoi khong
bat duoc; progress hai may tach hai dong. Chuan hoa NFC sau strip
truoc kiem cap/ghi nhu duong tao thuong.
"""
from __future__ import annotations

import unicodedata
import uuid

from app.services.sync import CustomWordPushItem, ProgressPushItem
from tests.world import USER1, run, seed_basic, utc

# ga NFC (U+304C) va NFD (ka U+304B + dakuten ket hop U+3099).
GA_NFC = "が"
GA_NFD = "が"
# pa NFC (U+3071) va NFD (ha U+306F + handakuten U+309A).
PA_NFC = "ぱ"
PA_NFD = "ぱ"


def _push(w, *, client_id, written, reading, progress=False):
    return run(w.sync.push(
        user_id=USER1,
        progress=[ProgressPushItem(
            custom_word_id=client_id, mastery_level="known",
            last_marked_at=utc(2026, 12, 10), reps=1,
        )] if progress else [],
        states=[],
        custom_words=[CustomWordPushItem(
            client_id=client_id, lesson_id=w.lesson_a1_l1.id,
            written_form=written, reading=reading, meaning="test",
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))


def test_nfd_then_nfc_same_pair_one_custom_row():
    assert unicodedata.normalize("NFC", GA_NFD) == GA_NFC
    assert unicodedata.normalize("NFC", PA_NFD) == PA_NFC
    w = seed_basic()
    first = _push(
        w, client_id=uuid.uuid4(),
        written=f" {GA_NFD} ", reading=PA_NFD, progress=True,
    )
    assert [(c.written_form, c.reading) for c in first.custom_words] == [
        (GA_NFC, PA_NFC)
    ]
    second = _push(
        w, client_id=uuid.uuid4(),
        written=GA_NFC, reading=PA_NFC, progress=True,
    )
    # Cung cap NFC: khop dong cu, khong tao dong trung thu hai.
    assert [c.id for c in second.custom_words] == [
        first.custom_words[0].id
    ]
    assert [r.custom_word_id for r in second.progress] == [
        first.custom_words[0].id
    ]


def test_existing_nfc_pair_nfd_push_maps_to_existing():
    w = seed_basic()
    first = _push(
        w, client_id=uuid.uuid4(), written=GA_NFC, reading=PA_NFC,
    )
    second = _push(
        w, client_id=uuid.uuid4(),
        written=GA_NFD, reading=PA_NFD, progress=True,
    )
    assert [c.id for c in second.custom_words] == [
        first.custom_words[0].id
    ]
    assert [r.custom_word_id for r in second.progress] == [
        first.custom_words[0].id
    ]


def test_already_nfc_and_ascii_unchanged():
    w = seed_basic()
    out = _push(
        w, client_id=uuid.uuid4(), written=" 猫 ", reading="ねこ",
    )
    assert [(c.written_form, c.reading) for c in out.custom_words] == [
        ("猫", "ねこ")
    ]
