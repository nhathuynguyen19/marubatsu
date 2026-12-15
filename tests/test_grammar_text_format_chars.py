"""Van ban ngu phap chua ky tu dinh dang vo hinh/bidi (Cf).

Exact-sequence: Admin tao diem ngu phap title toan Cf, pattern
chua bidi override, search_keywords chua zero-width, vi du/tag/
nguon chua Cf, sua diem dang tot bang notes chua Cf. Truong van
ban ngu phap da strip/NFC (#847) va cap tu/nghia da chan Cf
(#866/#869), nhung ngu phap ghi nguyen van Cf: title toan
zero-width qua kiem trong thanh diem trang, bidi dao chieu hien
thi mau cau, search_keywords/tag/source_title chua Cf tach khoa
tim kiem/slug/unique nguon khoi ban sach. Phai chan truoc
mutation o ca tao + sua; van ban sach giu nguyen.
"""

from __future__ import annotations

import unicodedata

import pytest

from app.services.errors import ValidationError
from tests.world import run, seed_basic

ZWSP = "\u200b"
BOM = "\ufeff"
BIDI = "\u202e"
ISOLATE = "\u2066"


def _create(w, **fields):
    base = {
        "lesson_id": w.lesson_a1_l1.id,
        "title": "điểm chính",
        "pattern": "〜です",
        "usage": "dùng",
        "examples": [],
    }
    base.update(fields)
    return run(w.catalog.create_grammar_point(**base))


def _saved(w, point_id):
    return run(
        w.grammar_points.get_by_id(
            point_id, include_deleted=True, include_inactive=True
        )
    )


def test_create_grammar_all_cf_title_rejected():
    assert unicodedata.category(ZWSP) == "Cf"
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        _create(w, title=f"{ZWSP}{BOM}")
    assert exc.value.reason == "grammar_format_chars"


def test_create_grammar_bidi_pattern_rejected():
    assert unicodedata.category(BIDI) == "Cf"
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        _create(w, pattern=f"{BIDI}〜です")
    assert exc.value.reason == "grammar_format_chars"


def test_create_grammar_zwsp_search_keywords_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        _create(w, search_keywords=f"khả{ZWSP}năng")
    assert exc.value.reason == "grammar_format_chars"


def test_create_grammar_example_cf_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        _create(
            w,
            examples_list=[
                {
                    "sentence_jp": f"日本語{ISOLATE}が話せます。",
                    "reading": "にほんごがはなせます",
                    "meaning_vi": "tôi nói được tiếng Nhật",
                }
            ],
        )
    assert exc.value.reason == "grammar_format_chars"


def test_create_grammar_tag_and_source_cf_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        _create(w, tags=[f"khả{ZWSP}năng"])
    assert exc.value.reason == "grammar_format_chars"
    with pytest.raises(ValidationError) as exc:
        _create(w, source_title=f"Maru{ZWSP}goto")
    assert exc.value.reason == "grammar_format_chars"


def test_update_grammar_cf_notes_rejected_keeps_old():
    w = seed_basic()
    point = _create(w, notes="chú ý trợ từ が")
    with pytest.raises(ValidationError) as exc:
        run(
            w.catalog.update_grammar_point(
                point.id, notes=f"chú ý{ZWSP}trợ từ"
            )
        )
    assert exc.value.reason == "grammar_format_chars"
    saved = _saved(w, point.id)
    assert saved.title == "điểm chính"
    assert saved.notes == "chú ý trợ từ が"


def test_create_grammar_clean_text_kept():
    w = seed_basic()
    point = _create(
        w,
        title="ＡＢ  CD",
        usage="dòng một\n\ndòng hai",
        meaning_vi="   ",
        tags=["khả năng"],
        source_title="Marugoto",
    )
    saved = _saved(w, point.id)
    assert saved.title == "ＡＢ  CD"
    assert saved.usage == "dòng một\n\ndòng hai"
    assert saved.meaning_vi is None
