"""Enum feedback duong ghi chua strip.

#824 da strip status/type o loc Admin, nhung create/update van so
enum nguyen van: type=" bug " va status=" resolved " bi
ValidationError du gia tri canonical hop le. Chuan hoa: strip truoc
kiem enum va luu canonical; toan khoang trang, hoa thuong, khoang
trang ben trong va gia tri sai that van ValidationError.
"""

from __future__ import annotations

import pytest

from app.services.errors import ValidationError
from tests.world import run, seed_basic


def test_create_padded_type_then_update_padded_status_exact_sequence():
    w = seed_basic()
    row = run(
        w.feedback_svc.create_feedback(
            None, type="  bug\t", content="lỗi học", page="/study"
        )
    )
    assert row.type == "bug"
    assert row.status == "new"
    assert [
        r.id for r in run(w.feedback_svc.list_all(type="bug", status="new"))
    ] == [row.id]

    updated = run(
        w.feedback_svc.update_feedback(
            row.id,
            status="\nresolved  ",
            admin_reply="  đã sửa  ",
            is_admin=True,
        )
    )
    assert updated.type == "bug"
    assert updated.status == "resolved"
    assert updated.admin_reply == "đã sửa"
    assert [
        r.id
        for r in run(
            w.feedback_svc.list_all(type=" bug ", status=" resolved ")
        )
    ] == [row.id]


def test_create_invalid_padded_type_still_rejected_without_row():
    w = seed_basic()
    for raw in ("   ", " Bug ", "bu g", " pending "):
        with pytest.raises(ValidationError):
            run(
                w.feedback_svc.create_feedback(
                    None, type=raw, content="không được tạo"
                )
            )
    assert run(w.feedback_svc.list_all()) == []


def test_update_invalid_padded_status_still_rejected_without_mutation():
    w = seed_basic()
    row = run(
        w.feedback_svc.create_feedback(
            None, type="suggestion", content="góp ý"
        )
    )
    before_updated_at = row.updated_at
    for raw in (None, "   ", " Resolved ", "in progress", " pending "):
        with pytest.raises(ValidationError):
            run(
                w.feedback_svc.update_feedback(
                    row.id,
                    status=raw,
                    admin_reply="không được ghi",
                    is_admin=True,
                )
            )
        assert row.status == "new"
        assert row.admin_reply is None
        assert row.updated_at == before_updated_at
