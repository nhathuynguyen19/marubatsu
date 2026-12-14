"""Regression: group_name kiến thức nền song song grammar course_id.

Cây cũ marubatsu-foundation-schema (fix-foundation-grammar-schema):
schema FoundationIn/Update nhận group_name, service lưu group, tạo
mới không gửi group_name thì mặc định = topic. Dev hiện đã có
schema + router model_dump + _clean_foundation_fields, nhưng tạo
mới bỏ trống group_name vẫn để None (lọc theo group không khớp,
/groups phải fallback topic). Khóa hành vi mặc định = topic.
"""

from __future__ import annotations

from tests.world import run, seed_basic


def test_foundation_group_name_schema_parallel_grammar():
    from app.schemas import (
        FoundationIn,
        FoundationOut,
        FoundationUpdateIn,
        GrammarPointIn,
        GrammarPointOut,
    )

    assert "group_name" in FoundationIn.model_fields
    assert "group_name" in FoundationUpdateIn.model_fields
    assert "group_name" in FoundationOut.model_fields
    assert "course_id" in GrammarPointIn.model_fields
    assert "course_id" in GrammarPointOut.model_fields


def test_create_foundation_group_name_defaults_to_topic():
    w = seed_basic()
    row = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="nhóm động từ",
            content="động từ nhóm 1, 2, 3",
        )
    )
    assert row.group_name == "nhóm động từ"
    # Lọc theo group khớp ngay mục vừa tạo.
    items, total = run(
        w.catalog.list_foundations(group_name="nhóm động từ")
    )
    assert total >= 1
    assert any(r.id == row.id for r in items)


def test_create_and_update_foundation_group_name_explicit():
    w = seed_basic()
    row = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="thể từ điển",
            group_name="  Chia thể động từ  ",
            content="động từ dạng từ điển",
        )
    )
    assert row.group_name == "Chia thể động từ"
    row = run(
        w.catalog.update_foundation(
            foundation_id=row.id,
            group_name="Động từ",
            is_admin=True,
        )
    )
    assert row.group_name == "Động từ"
    # Xóa group bằng chuỗi rỗng -> None (fallback topic ở /groups).
    row = run(
        w.catalog.update_foundation(
            foundation_id=row.id,
            group_name="",
            is_admin=True,
        )
    )
    assert row.group_name is None
