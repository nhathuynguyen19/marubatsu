"""Admin reply feedback toan khoang trang/thua khoang trang.

create_feedback da strip content + chan trong, page/context strip
ve None, nhung update_feedback ghi admin_reply nguyen van: tra loi
toan khoang trang thanh chuoi trang (thay nhu da tra loi nhung
trang), thua khoang trang hai dau khong nhat quan voi content.
Chuan hoa: strip, trong -> None (xoa tra loi nhu admin_reply=None
san co), khoang trang/xuong dong ben trong giu nguyen.
"""

from __future__ import annotations

from tests.world import run, seed_basic


def _make_user(w, email):
    res = run(
        w.auth.register(
            email=email, password="Matkhau123!", name="Test",
            consent=True,
        )
    )
    assert res.user_id is not None
    user = run(w.users.get_by_email(email))
    assert user is not None
    return user


def test_admin_reply_whitespace_only_clears_reply():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    row = w.feedback(user.id, type="bug", content="lỗi")
    updated = run(
        w.feedback_svc.update_feedback(
            row.id, admin_reply="đang xem", is_admin=True
        )
    )
    assert updated.admin_reply == "đang xem"
    updated = run(
        w.feedback_svc.update_feedback(
            row.id, admin_reply="  \t\n ", is_admin=True
        )
    )
    assert updated.admin_reply is None


def test_admin_reply_padded_is_stripped_inner_kept():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    row = w.feedback(user.id, type="bug", content="lỗi")
    updated = run(
        w.feedback_svc.update_feedback(
            row.id,
            admin_reply="  đã sửa\n\n  cảm ơn bạn  ",
            is_admin=True,
        )
    )
    assert updated.admin_reply == "đã sửa\n\n  cảm ơn bạn"


def test_admin_reply_status_only_keeps_reply():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    row = w.feedback(user.id, type="bug", content="lỗi")
    run(
        w.feedback_svc.update_feedback(
            row.id, admin_reply="đang xem", is_admin=True
        )
    )
    updated = run(
        w.feedback_svc.update_feedback(
            row.id, status="resolved", is_admin=True
        )
    )
    assert updated.admin_reply == "đang xem"
