"""Test FeedbackService — World/fakes, khong can Postgres that.

KHONG import app.main o day: file nay xep truoc
tests/test_integration_postgres.py theo thu tu abc, ma app.main keo
theo app.config (settings dong bang DATABASE_URL) se lam fixture
tich hop chay alembic len sai DB. Test router nam o
tests/test_routers.py (xep sau integration).
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.services.errors import (
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from tests.world import run, seed_basic, utc


def _make_user(w, email, role="user"):
    res = run(
        w.auth.register(
            email=email, password="MatKhau123!", name="Test", consent=True
        )
    )
    assert res.user_id is not None
    user = run(w.users.get_by_email(email))
    assert user is not None
    if role != "user":
        user.role = role
        run(w.users.update(user))
    return user


# -- Service --------------------------------------------------------------


def test_service_create_valid():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    row = run(
        w.feedback_svc.create_feedback(
            user.id, type="bug", content="  nút bấm bị lỗi  "
        )
    )
    assert row.status == "new"
    assert row.admin_reply is None
    assert row.user_id == user.id
    assert row.content == "nút bấm bị lỗi"


def test_service_create_invalid_type():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    with pytest.raises(ValidationError):
        run(
            w.feedback_svc.create_feedback(
                user.id, type="khong-co", content="x"
            )
        )


def test_service_create_content_bounds():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    with pytest.raises(ValidationError):
        run(w.feedback_svc.create_feedback(user.id, type="bug", content=""))
    with pytest.raises(ValidationError):
        run(
            w.feedback_svc.create_feedback(user.id, type="bug", content="   ")
        )
    with pytest.raises(ValidationError):
        run(
            w.feedback_svc.create_feedback(
                user.id, type="bug", content="x" * 5001
            )
        )
    row = run(
        w.feedback_svc.create_feedback(
            user.id, type="other", content="y" * 5000
        )
    )
    assert len(row.content) == 5000


def test_service_create_spam_limit_10_per_hour():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    for i in range(10):
        run(
            w.feedback_svc.create_feedback(
                user.id, type="bug", content=f"lỗi {i}"
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.feedback_svc.create_feedback(
                user.id, type="bug", content="lỗi 11"
            )
        )


def test_service_list_mine_newest_first():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    other = _make_user(w, "other@example.com")
    w.feedback(
        user.id, type="bug", content="cũ", created_at=utc(2026, 12, 1)
    )
    w.feedback(
        user.id,
        type="suggestion",
        content="mới",
        created_at=utc(2026, 12, 5),
    )
    w.feedback(
        other.id,
        type="bug",
        content="của người khác",
        created_at=utc(2026, 12, 6),
    )
    rows = run(w.feedback_svc.list_mine(user.id))
    assert [r.content for r in rows] == ["mới", "cũ"]


def test_service_list_all_filters():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    other = _make_user(w, "other@example.com")
    w.feedback(user.id, type="bug", content="a", status="new")
    w.feedback(
        user.id,
        type="suggestion",
        content="b",
        status="in_progress",
    )
    w.feedback(other.id, type="bug", content="c", status="resolved")
    assert len(run(w.feedback_svc.list_all())) == 3
    assert [r.content for r in run(w.feedback_svc.list_all(status="new"))] == [
        "a"
    ]
    assert {
        r.content for r in run(w.feedback_svc.list_all(type="bug"))
    } == {"a", "c"}
    assert {
        r.content
        for r in run(w.feedback_svc.list_all(user_id=other.id))
    } == {"c"}
    assert {
        r.content
        for r in run(
            w.feedback_svc.list_all(status="resolved", type="bug")
        )
    } == {"c"}
    assert run(w.feedback_svc.list_all(status="closed")) == []


def test_service_list_all_invalid_filter():
    w = seed_basic()
    with pytest.raises(ValidationError):
        run(w.feedback_svc.list_all(status="khong-co"))
    with pytest.raises(ValidationError):
        run(w.feedback_svc.list_all(type="khong-co"))


def test_service_get_feedback_access():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    other = _make_user(w, "other@example.com")
    admin = _make_user(w, "admin@example.com", role="admin")
    row = w.feedback(user.id, type="bug", content="của tôi")
    got = run(
        w.feedback_svc.get_feedback(
            row.id, user_id=user.id, is_admin=False
        )
    )
    assert got.id == row.id
    got = run(
        w.feedback_svc.get_feedback(
            row.id, user_id=admin.id, is_admin=True
        )
    )
    assert got.id == row.id
    with pytest.raises(ForbiddenError):
        run(
            w.feedback_svc.get_feedback(
                row.id, user_id=other.id, is_admin=False
            )
        )
    with pytest.raises(NotFoundError):
        run(
            w.feedback_svc.get_feedback(
                uuid4(), user_id=user.id, is_admin=False
            )
        )


def test_service_update_feedback_admin():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    row = w.feedback(user.id, type="bug", content="lỗi")
    updated = run(
        w.feedback_svc.update_feedback(
            row.id,
            status="in_progress",
            admin_reply="đang xem",
            is_admin=True,
        )
    )
    assert updated.status == "in_progress"
    assert updated.admin_reply == "đang xem"
    # Đổi tiếp chỉ status — admin_reply giữ nguyên.
    updated = run(
        w.feedback_svc.update_feedback(
            row.id, status="resolved", is_admin=True
        )
    )
    assert updated.status == "resolved"
    assert updated.admin_reply == "đang xem"
    # Xóa trả lời: truyền null.
    updated = run(
        w.feedback_svc.update_feedback(
            row.id, admin_reply=None, is_admin=True
        )
    )
    assert updated.admin_reply is None


def test_service_update_feedback_stamps_updated_at():
    # Hồi quy lỗi live 12:57 (10/12): PATCH 500 MissingGreenlet vì
    # updated_at (onupdate) bị expire sau flush. Service phải đóng
    # dấu bằng giờ Python để entity trả về mang sẵn giá trị mới.
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    row = w.feedback(
        user.id, type="bug", content="lỗi", created_at=utc(2026, 12, 1)
    )
    before = row.updated_at
    assert before is not None
    updated = run(
        w.feedback_svc.update_feedback(
            row.id, status="resolved", is_admin=True
        )
    )
    assert updated.updated_at is not None
    assert updated.updated_at > before


def test_service_update_feedback_guards():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    row = w.feedback(user.id, type="bug", content="lỗi")
    with pytest.raises(ForbiddenError):
        run(
            w.feedback_svc.update_feedback(
                row.id, status="resolved", is_admin=False
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.feedback_svc.update_feedback(
                row.id, status="khong-co", is_admin=True
            )
        )
    with pytest.raises(ValidationError):
        run(w.feedback_svc.update_feedback(row.id, is_admin=True))
    with pytest.raises(NotFoundError):
        run(
            w.feedback_svc.update_feedback(
                uuid4(), status="resolved", is_admin=True
            )
        )




def test_feedback_context_schema_admin_filter():
    from app.schemas import FeedbackCreateIn, FeedbackOut

    assert "context_type" in FeedbackCreateIn.model_fields
    assert "context_id" in FeedbackCreateIn.model_fields
    assert "context_type" in FeedbackOut.model_fields
    assert "context_id" in FeedbackOut.model_fields
