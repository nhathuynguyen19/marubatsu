"""Admin kiến thức nền: slug/tags/group_name chưa chuẩn hóa NFC.

Exact-sequence: Admin tạo foundation với slug tiếng Việt dạng NFD
(ế = e + dấu mũ + dấu sắc kết hợp), tags [NFD, NFC] cùng một tag và
group_name dạng NFD; rồi tạo/sửa foundation khác với dạng NFC.
Trước sửa slug NFD bị ValidationError (ký tự kết hợp không isalnum)
dù dạng NFC hợp lệ, tags lọt dedupe thành hai tag trùng và
group_name tách hai nhóm. Sau sửa strip + NFC tại
_clean_foundation_fields trước validate slug/dedupe tags, khoảng
trắng bên trong và hoa thường group_name giữ nguyên.
"""

from __future__ import annotations

import unicodedata

import pytest

from app.services.errors import ValidationError
from tests.world import run, seed_basic

SLUG_NFC = "tiếng-nhật"
SLUG_NFD = unicodedata.normalize("NFD", SLUG_NFC)
TAG_NFC = "động từ"
TAG_NFD = unicodedata.normalize("NFD", TAG_NFC)
GROUP_NFC = "Ngữ pháp cơ bản"
GROUP_NFD = unicodedata.normalize("NFD", GROUP_NFC)


def _create(w, topic, **fields):
    body = {"topic": topic, "content": "nội dung", "example": "食べる"}
    body.update(fields)
    return run(w.catalog.create_foundation(is_admin=True, **body))


def test_create_slug_nfd_accepted_as_nfc_and_duplicate_blocked():
    assert SLUG_NFD != SLUG_NFC
    w = seed_basic()

    row = _create(w, "slug nfc", slug=f"  {SLUG_NFD}  ")

    assert row.slug == SLUG_NFC
    # Dạng NFC của cùng slug phải bị bắt trùng như một slug.
    with pytest.raises(ValidationError):
        _create(w, "slug trùng", slug=SLUG_NFC)


def test_create_tags_nfd_nfc_same_tag_once():
    assert TAG_NFD != TAG_NFC
    w = seed_basic()

    row = _create(w, "tags nfc", tags=[TAG_NFD, TAG_NFC, "N5"])

    assert sorted(row.tags) == sorted([TAG_NFC, "n5"])


def test_update_group_name_nfd_normalized_inner_space_case_kept():
    assert GROUP_NFD != GROUP_NFC
    w = seed_basic()
    row = _create(w, "nhóm nfc", group_name=GROUP_NFD)
    assert row.group_name == GROUP_NFC

    updated = run(
        w.catalog.update_foundation(
            foundation_id=row.id,
            group_name="ngữ  Pháp",
            is_admin=True,
        )
    )

    assert updated.group_name == "ngữ  Pháp"
