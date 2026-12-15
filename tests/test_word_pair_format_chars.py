"""Mat chu/cach doc chua ky tu dinh dang vo hinh/bidi (Cf).

Exact-sequence: tao tu tu tao mat chu chen U+200B nhin giong tu
Kho da co, sua tu tu tao cach doc chen U+202E, Admin sua Kho mat
chu chen U+FEFF, sync push custom chen U+2066, tra cap dan tu
web/PDF chen Cf. Cac duong ghi chi strip + NFC nen Cf lot nguyen
van: tu nhin giong het nhung khac chuoi, ne kiem trung theo mat
chu, tach dong custom/tien do/counts; mat chu toan Cf qua kiem
trong. Sau sua: duong ghi truc tiep chan truoc mutation, sync bo
qua item nhiem Cf khong hong ca lo, tra cap loai Cf khoi khoa
truy van de khop tu sach.
"""

from __future__ import annotations

import unicodedata
import uuid

import pytest

from app.services.errors import ValidationError
from app.services.sync import CustomWordPushItem, ProgressPushItem
from tests.world import USER1, run, seed_basic, utc

ZWSP = "\u200b"      # U+200B zero-width space
BOM = "\ufeff"       # U+FEFF
BIDI = "\u202e"      # U+202E right-to-left override
ISOLATE = "\u2066"   # U+2066 left-to-right isolate


def test_create_custom_word_cf_written_form_rejected():
    assert unicodedata.category(ZWSP) == "Cf"
    w = seed_basic()
    # "cao" nhin giong tu Kho w_takai nhung chen zero-width.
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.create_custom_word(
                user_id=USER1,
                lesson_id=w.lesson_a1_l1.id,
                written_form=f"高{ZWSP}い",
                reading="たかい",
                meaning="cao",
            )
        )
    assert exc.value.reason == "word_format_chars"


def test_create_custom_word_cf_only_written_form_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.create_custom_word(
                user_id=USER1,
                lesson_id=w.lesson_a1_l1.id,
                written_form=f" {ZWSP}{BOM} ",
                reading="たかい",
                meaning="cao",
            )
        )
    assert exc.value.reason == "word_format_chars"


def test_update_custom_word_cf_reading_rejected_row_unchanged():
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
                reading=f"とも{BIDI}だち",
                meaning="bạn bè",
            )
        )
    assert exc.value.reason == "word_format_chars"
    assert created.custom_word.reading == "ともだち"


def test_admin_update_kho_word_cf_written_form_rejected():
    assert unicodedata.category(BOM) == "Cf"
    w = seed_basic()
    word = w.w_takai
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.update_kho_word(
                word_id=word.id,
                written_form=f"{BOM}高い",
                reading=word.reading,
                meaning=word.meaning,
                is_admin=True,
            )
        )
    assert exc.value.reason == "word_format_chars"
    assert word.written_form == "高い"


def test_sync_push_custom_cf_skipped_batch_survives():
    assert unicodedata.category(ISOLATE) == "Cf"
    w = seed_basic()
    bad_id, good_id = uuid.uuid4(), uuid.uuid4()
    out = run(w.sync.push(
        user_id=USER1,
        progress=[
            ProgressPushItem(
                custom_word_id=bad_id, mastery_level="known",
                last_marked_at=utc(2026, 12, 10), reps=1,
            ),
            ProgressPushItem(
                custom_word_id=good_id, mastery_level="known",
                last_marked_at=utc(2026, 12, 10), reps=1,
            ),
        ],
        states=[],
        custom_words=[
            CustomWordPushItem(
                client_id=bad_id, lesson_id=w.lesson_a1_l1.id,
                written_form=f"高{ISOLATE}い", reading="たかい",
                meaning="cao",
            ),
            CustomWordPushItem(
                client_id=good_id, lesson_id=w.lesson_a1_l1.id,
                written_form="ともだち", reading="ともだち",
                meaning="bạn bè",
            ),
        ],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    # Item nhiem Cf bi bo qua (khong tao dong, khong anh xa tien
    # do), item sach trong cung lo van ghi binh thuong.
    assert [(c.written_form, c.reading) for c in out.custom_words] == [
        ("ともだち", "ともだち")
    ]
    assert [r.custom_word_id for r in out.progress] == [
        out.custom_words[0].id
    ]


def test_by_pair_cf_query_finds_clean_word():
    w = seed_basic()
    found = run(
        w.catalog.find_word_by_pair(f"高{ZWSP}い", f"た{BOM}かい")
    )
    assert found is not None and found.id == w.w_takai.id
    # Tu sach van khop, tu khong ton tai van None.
    found = run(w.catalog.find_word_by_pair("高い", "たかい"))
    assert found is not None and found.id == w.w_takai.id
    assert run(w.catalog.find_word_by_pair("安い", "やすい")) is None
