"""Nghia tu chua chuan hoa NFC nhu cap written_form/reading.

Exact-sequence: tao tu tu tao nghia NFD, sua tu tu tao nghia NFD
tieng Nhat, Admin sua Kho nghia NFD, sync push custom nghia NFD.
Cap tu da strip + NFC (#811) va nghia da strip -> None (#802),
nhung nghia ghi nguyen van dang NFD nen cung mot nghia nhin thay
luu hai dang tuy client/may gui. Sau sua nghia phai NFC sau strip,
khoang trang ben trong giu nguyen, toan khoang trang van None.
"""

from __future__ import annotations

import unicodedata
import uuid

from app.services.sync import CustomWordPushItem
from tests.world import USER1, run, seed_basic, utc

# "ban than" NFD: a + dot-below ket hop, a + circumflex ket hop.
BAN_THAN_NFC = "bạn thân"
BAN_THAN_NFD = unicodedata.normalize("NFD", BAN_THAN_NFC)
# ga NFC (U+304C) va NFD (ka U+304B + dakuten ket hop U+3099).
GA_NFC = "が"
GA_NFD = "が"


def test_create_custom_word_nfd_meaning_stored_nfc():
    assert BAN_THAN_NFD != BAN_THAN_NFC
    w = seed_basic()
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち",
            reading="ともだち",
            meaning=f"  {BAN_THAN_NFD}  ",
        )
    )
    assert result.custom_word.meaning == BAN_THAN_NFC


def test_update_custom_word_nfd_meaning_stored_nfc():
    assert unicodedata.normalize("NFC", GA_NFD) == GA_NFC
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
            meaning=f"{GA_NFD}  {BAN_THAN_NFD}",
        )
    )
    # Khoang trang ben trong giu nguyen, chi gop dang ky tu.
    assert updated.custom_word.meaning == f"{GA_NFC}  {BAN_THAN_NFC}"


def test_admin_update_kho_word_nfd_meaning_stored_nfc():
    w = seed_basic()
    word = w.w_takai
    updated = run(
        w.words_svc.update_kho_word(
            word_id=word.id,
            written_form=word.written_form,
            reading=word.reading,
            meaning=BAN_THAN_NFD,
            is_admin=True,
        )
    )
    assert updated.meaning == BAN_THAN_NFC


def test_sync_push_custom_nfd_meaning_stored_nfc():
    w = seed_basic()
    out = run(w.sync.push(
        user_id=USER1,
        progress=[],
        states=[],
        custom_words=[CustomWordPushItem(
            client_id=uuid.uuid4(), lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち", reading="ともだち",
            meaning=f" {BAN_THAN_NFD} ",
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    assert [c.meaning for c in out.custom_words] == [BAN_THAN_NFC]
