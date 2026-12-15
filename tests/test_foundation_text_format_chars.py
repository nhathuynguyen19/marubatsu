"""Van ban kien thuc nen chua ky tu dinh dang vo hinh/bidi (Cf).

Exact-sequence: Admin tao kien thuc nen topic toan Cf, content
chua bidi override, search_keywords chua zero-width, group_name/
tag/example/summary chua Cf, sua ban dang tot bang content chua
Cf. Truong van ban kien thuc nen da strip/NFC (#817/#849) va
van ban ngu phap da chan Cf (#873), nhung kien thuc nen ghi
nguyen van Cf: topic/content toan zero-width qua kiem trong
thanh ban trang, bidi dao chieu hien thi noi dung,
group_name/tag/search_keywords chua Cf tach nhom/tag dedupe/
khoa tim kiem khoi ban sach. Phai chan truoc mutation o ca
tao + sua; van ban sach giu nguyen.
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
    base = {"topic": "chủ đề chính", "content": "nội dung"}
    base.update(fields)
    return run(w.catalog.create_foundation(is_admin=True, **base))


def test_create_foundation_all_cf_topic_rejected():
    assert unicodedata.category(ZWSP) == "Cf"
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        _create(w, topic=f"{ZWSP}{BOM}")
    assert exc.value.reason == "foundation_format_chars"


def test_create_foundation_bidi_content_rejected():
    assert unicodedata.category(BIDI) == "Cf"
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        _create(w, content=f"nội dung {BIDI}đảo chiều")
    assert exc.value.reason == "foundation_format_chars"


def test_create_foundation_zero_width_search_keywords_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError) as exc:
        _create(w, search_keywords=f"tiếng{ZWSP}nhật")
    assert exc.value.reason == "foundation_format_chars"


def test_create_foundation_cf_group_tag_example_summary_rejected():
    assert unicodedata.category(ISOLATE) == "Cf"
    w = seed_basic()
    for fields in (
        {"group_name": f"nhóm{ISOLATE} một"},
        {"tags": ["sạch", f"tag{ZWSP}"]},
        {"tags": [ZWSP]},
        {"example": f"が{BOM}っこう"},
        {"summary": f"tóm {BIDI}tắt"},
    ):
        with pytest.raises(ValidationError) as exc:
            _create(w, **fields)
        assert exc.value.reason == "foundation_format_chars"


def test_update_foundation_cf_rejected_keeps_old():
    w = seed_basic()
    row = _create(w)
    with pytest.raises(ValidationError) as exc:
        run(
            w.catalog.update_foundation(
                foundation_id=row.id,
                is_admin=True,
                content=f"sửa {ZWSP}hỏng",
            )
        )
    assert exc.value.reason == "foundation_format_chars"
    assert row.content == "nội dung"


def test_clean_foundation_text_kept():
    w = seed_basic()
    row = _create(
        w,
        topic="ＡＢＣ chủ  đề",
        content="nội  dung\n\nđoạn hai が",
        group_name="nhóm một",
        tags=["Tag Một", "tag một"],
        search_keywords="tiếng nhật が",
    )
    assert row.topic == "ＡＢＣ chủ  đề"
    assert row.content == "nội  dung\n\nđoạn hai が"
    assert row.group_name == "nhóm một"
    assert row.tags == ["tag một"]
    assert row.search_keywords == "tiếng nhật が"
