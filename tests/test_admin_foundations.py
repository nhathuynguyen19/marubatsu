"""Test Admin kiến thức nền — tạo/sửa/xóa mềm/danh sách (World/fakes).

Không import app.main.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.services.errors import ForbiddenError, NotFoundError, ValidationError
from tests.world import run, seed_basic


def _body(**kw):
    d = {
        "topic": "nhóm động từ",
        "content": "động từ nhóm 1, 2, 3",
        "example": "食べる",
    }
    d.update(kw)
    return d


def test_create_foundation_ok():
    w = seed_basic()
    row = run(w.catalog.create_foundation(is_admin=True, **_body()))
    assert row.topic == "nhóm động từ"
    assert row.content == "động từ nhóm 1, 2, 3"
    assert row.example == "食べる"
    assert row.is_deleted is False


def test_create_foundation_guards():
    w = seed_basic()
    with pytest.raises(ForbiddenError):
        run(w.catalog.create_foundation(is_admin=False, **_body()))
    with pytest.raises(ValidationError):
        run(w.catalog.create_foundation(is_admin=True, **_body(topic="   ")))
    with pytest.raises(ValidationError):
        run(w.catalog.create_foundation(is_admin=True, **_body(content="")))
    with pytest.raises(ValidationError):
        run(
            w.catalog.create_foundation(
                is_admin=True, **_body(topic="x" * 101)
            )
        )


def test_update_foundation_partial_ok_and_guards():
    w = seed_basic()
    f = w.foundation()
    # Chỉ sửa topic — content/example giữ nguyên.
    row = run(
        w.catalog.update_foundation(
            foundation_id=f.id, topic="thể từ điển", is_admin=True
        )
    )
    assert row.topic == "thể từ điển"
    assert row.content == "nội dung kiến thức nền"
    assert row.example is None
    # Sửa example rồi xóa ví dụ bằng chuỗi rỗng.
    row = run(
        w.catalog.update_foundation(
            foundation_id=f.id, example="行く", is_admin=True
        )
    )
    assert row.example == "行く"
    row = run(
        w.catalog.update_foundation(
            foundation_id=f.id, example="", is_admin=True
        )
    )
    assert row.example is None
    with pytest.raises(NotFoundError):
        run(
            w.catalog.update_foundation(
                foundation_id=uuid4(), topic="x", is_admin=True
            )
        )
    with pytest.raises(ForbiddenError):
        run(
            w.catalog.update_foundation(
                foundation_id=f.id, topic="x", is_admin=False
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.catalog.update_foundation(
                foundation_id=f.id, topic="   ", is_admin=True
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.catalog.update_foundation(
                foundation_id=f.id, topic="x" * 101, is_admin=True
            )
        )


def test_list_foundations_filters_and_pagination():
    w = seed_basic()
    f1 = w.foundation(topic="nhóm động từ")
    w.foundation(topic="thể từ điển")
    items, total = run(w.catalog.list_foundations())
    assert total >= 2
    page1, total1 = run(w.catalog.list_foundations(limit=1, offset=0))
    page2, total2 = run(w.catalog.list_foundations(limit=1, offset=1))
    assert total1 == total2 and len(page1) == 1 and len(page2) == 1
    assert page1[0].id != page2[0].id
    with pytest.raises(ValidationError):
        run(w.catalog.list_foundations(offset=-1))
    with pytest.raises(ValidationError):
        run(w.catalog.list_foundations(limit=-1))
    # Xóa mềm f1 rồi lọc theo is_deleted.
    run(w.catalog.delete_foundation(foundation_id=f1.id, is_admin=True))
    items, total = run(w.catalog.list_foundations())
    assert all(r.id != f1.id for r in items)
    items, total = run(w.catalog.list_foundations(is_deleted=True))
    assert total == 1 and items[0].id == f1.id


def test_delete_foundation_soft_delete_and_restore():
    w = seed_basic()
    f = w.foundation()
    row = run(w.catalog.delete_foundation(foundation_id=f.id, is_admin=True))
    assert row.is_deleted is True
    items, total = run(w.catalog.list_foundations())
    assert all(r.id != f.id for r in items)
    # Khôi phục qua PATCH với is_deleted=False.
    row = run(
        w.catalog.update_foundation(
            foundation_id=f.id, is_deleted=False, is_admin=True
        )
    )
    assert row.is_deleted is False
    items, total = run(w.catalog.list_foundations())
    assert any(r.id == f.id for r in items)


def test_delete_foundation_guards():
    w = seed_basic()
    f = w.foundation()
    with pytest.raises(ForbiddenError):
        run(w.catalog.delete_foundation(foundation_id=f.id, is_admin=False))
    with pytest.raises(NotFoundError):
        run(
            w.catalog.delete_foundation(
                foundation_id=uuid4(), is_admin=True
            )
        )
    # Xóa rồi xóa lại -> 404 (đã xóa mềm thì get_by_id mặc định
    # không thấy nữa, như điểm ngữ pháp).
    run(w.catalog.delete_foundation(foundation_id=f.id, is_admin=True))
    with pytest.raises(NotFoundError):
        run(
            w.catalog.delete_foundation(
                foundation_id=f.id, is_admin=True
            )
        )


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
