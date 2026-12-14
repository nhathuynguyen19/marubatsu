"""Admin ngữ pháp: tag/nguồn chưa chuẩn hóa NFC.

Exact-sequence: Admin tạo điểm với tags ["〜が" NFC, "〜が" NFD]
(〜か + dakuten kết hợp) và source_title tiếng Việt dạng NFD,
rồi sửa/tạo điểm khác với dạng NFC. grammar_tags.name/slug và
grammar_sources.title đều unique, repository get-or-create theo
chuỗi nguyên văn nên trước sửa thành hai dòng tag/nguồn trùng
nhau. Sau sửa strip + NFC tại service trước dedupe/ghi, khoảng
trắng bên trong và hoa thường của source_title giữ nguyên.
"""

from __future__ import annotations

import unicodedata

from tests.world import run, seed_basic

TAG_NFC = "〜が"
TAG_NFD = unicodedata.normalize("NFD", TAG_NFC)
SOURCE_NFC = "Sách ngữ pháp"
SOURCE_NFD = unicodedata.normalize("NFD", SOURCE_NFC)


def _create(w, title, **fields):
    return run(
        w.catalog.create_grammar_point(
            lesson_id=w.lesson_a1_l1.id,
            title=title,
            pattern=title,
            usage="dùng",
            examples=[],
            **fields,
        )
    )


def _saved(w, point_id):
    return run(
        w.grammar_points.get_by_id(
            point_id, include_deleted=True, include_inactive=True
        )
    )


def test_create_tags_nfd_nfc_same_tag_once():
    assert TAG_NFD != TAG_NFC
    w = seed_basic()

    point = _create(
        w, "điểm tag nfc", tags=[TAG_NFD, TAG_NFC, "V-て"]
    )

    assert sorted(point.tags) == sorted([TAG_NFC, "V-て"])


def test_create_source_title_nfd_normalized_nfc():
    assert SOURCE_NFD != SOURCE_NFC
    w = seed_basic()

    point = _create(w, "điểm nguồn nfc", source_title=SOURCE_NFD)
    point2 = _create(
        w, "điểm nguồn hai", source_title=f"  {SOURCE_NFC}  "
    )

    assert _saved(w, point.id).source_title == SOURCE_NFC
    assert _saved(w, point2.id).source_title == SOURCE_NFC


def test_update_tag_source_nfc_inner_space_and_case_kept():
    w = seed_basic()
    point = _create(w, "điểm chính", tags=["gốc"])

    updated = run(
        w.catalog.update_grammar_point(
            point.id,
            tags=[TAG_NFD, "hai  khoảng"],
            source_title="sách  Ngữ pháp",
        )
    )

    assert sorted(updated.tags) == sorted([TAG_NFC, "hai  khoảng"])
    assert _saved(w, point.id).source_title == "sách  Ngữ pháp"
