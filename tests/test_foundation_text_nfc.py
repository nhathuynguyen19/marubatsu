"""Admin kiến thức nền: trường văn bản chưa chuẩn hóa NFC.

Exact-sequence: Admin tạo foundation với topic/content/example/
summary/search_keywords dạng NFD (tiếng Việt xếp dấu, dakuten kết
hợp), không gửi group_name nên group mặc định lấy topic; rồi sửa
bằng dạng NFD khác. Trước sửa các trường này mới strip nên ghi NFD
nguyên văn, group mặc định cũng NFD lệch nhóm NFC (#817). Sau sửa
NFC sau strip tại _clean_foundation_fields, trống → None/chặn trống
giữ nguyên, khoảng trắng bên trong giữ nguyên, fullwidth/zero-width
không gộp (không NFKC).
"""

from __future__ import annotations

import unicodedata

import pytest

from app.services.errors import ValidationError
from tests.world import run, seed_basic


def nfd(s: str) -> str:
    return unicodedata.normalize("NFD", s)


TOPIC = "Tiếng Nhật cơ bản"
CONTENT = "Nội dung ờ ậ\nDòng hai が"
EXAMPLE = "がっこうへ行きます"
SUMMARY = "Tóm tắt ế"
KEYWORDS = "tiếng nhật が"


def test_create_text_fields_nfd_stored_nfc_group_defaults_nfc():
    for s in (TOPIC, CONTENT, EXAMPLE, SUMMARY, KEYWORDS):
        assert nfd(s) != s
    w = seed_basic()

    row = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic=f"  {nfd(TOPIC)}  ",
            content=nfd(CONTENT),
            example=nfd(EXAMPLE),
            summary=nfd(SUMMARY),
            search_keywords=nfd(KEYWORDS),
        )
    )

    assert row.topic == TOPIC
    assert row.content == CONTENT
    assert row.example == EXAMPLE
    assert row.summary == SUMMARY
    assert row.search_keywords == KEYWORDS
    # Không gửi group_name: mặc định = topic đã chuẩn hóa NFC.
    assert row.group_name == TOPIC


def test_update_text_fields_nfd_stored_nfc():
    w = seed_basic()
    row = run(
        w.catalog.create_foundation(
            is_admin=True, topic="gốc", content="nội dung gốc"
        )
    )

    updated = run(
        w.catalog.update_foundation(
            foundation_id=row.id,
            is_admin=True,
            topic=nfd(TOPIC),
            content=nfd(CONTENT),
            example=nfd(EXAMPLE),
            summary=nfd(SUMMARY),
            search_keywords=nfd(KEYWORDS),
        )
    )

    assert updated.topic == TOPIC
    assert updated.content == CONTENT
    assert updated.example == EXAMPLE
    assert updated.summary == SUMMARY
    assert updated.search_keywords == KEYWORDS


def test_blank_optional_none_inner_space_and_required_blank_kept():
    w = seed_basic()
    row = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="chủ  đề",
            content="nội  dung\n\nđoạn hai",
            example="   ",
            summary="\t",
            search_keywords="  ",
        )
    )
    assert row.topic == "chủ  đề"
    assert row.content == "nội  dung\n\nđoạn hai"
    assert row.example is None
    assert row.summary is None
    assert row.search_keywords is None

    with pytest.raises(ValidationError):
        run(
            w.catalog.create_foundation(
                is_admin=True, topic="   ", content="nội dung"
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.catalog.update_foundation(
                foundation_id=row.id, is_admin=True, content="  "
            )
        )


def test_fullwidth_zero_width_not_folded():
    w = seed_basic()
    row = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="ＡＢＣ",
            content="a​b ｱｲ",
            summary="ｶﾞ",
        )
    )
    assert row.topic == "ＡＢＣ"
    assert row.content == "a​b ｱｲ"
    assert row.summary == "ｶﾞ"
