"""Regression tour_seen mặc định False / None -> False.

Lỗi gốc: register tạo User không truyền tour_seen, object chưa
flush/refresh giữ None (dù cột DB NOT NULL default false) nên
UserOut.model_validate vỡ ValidationError, kéo theo test_last_sync
fail và nguy cơ /auth/me 500 với object cũ/chưa refresh.
Sửa hai lớp: tạo User đặt tour_seen=False tường minh (register +
admin tạo) và UserOut/SidebarStateOut nhận None -> False.
"""

from __future__ import annotations

from app.routers.auth import me
from app.schemas import SidebarStateOut, UserOut
from tests.test_auth import PASSWORD, register_user, seed_admin
from tests.world import World, run, seed_basic


def test_register_then_user_out_and_auth_me_tour_seen_false():
    """Exact sequence: register -> UserOut -> GET /auth/me (me())."""
    w = seed_basic()
    user = register_user(w, "tour@example.com")
    assert user.tour_seen is False
    assert UserOut.model_validate(user).tour_seen is False
    out = run(me(user=user, states=w.study_state))
    assert out.tour_seen is False
    assert out.last_sync_at is None


def test_admin_create_user_tour_seen_false():
    w = World()
    admin = seed_admin(w, "admin-tour@example.com")
    created = run(
        w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="moi-tour@example.com",
            password=PASSWORD,
            name="Người mới",
        )
    )
    assert created.tour_seen is False
    assert UserOut.model_validate(created).tour_seen is False


def test_user_out_none_tour_seen_is_false_old_object():
    """Object cũ/chưa refresh giữ None vẫn serialize được."""
    w = seed_basic()
    user = register_user(w, "cu-tour@example.com")
    user.tour_seen = None  # mô phỏng object chưa flush/dữ liệu cũ
    assert UserOut.model_validate(user).tour_seen is False
    out = run(me(user=user, states=w.study_state))
    assert out.tour_seen is False
    assert SidebarStateOut(tour_seen=None).tour_seen is False


def test_set_tour_seen_true_then_false_roundtrip():
    """Edit quan hệ: đánh dấu đã xem rồi xem lại, UserOut theo đúng."""
    w = seed_basic()
    user = register_user(w, "roundtrip-tour@example.com")
    updated = run(w.auth.set_tour_seen(user_id=user.id, tour_seen=True))
    assert updated.tour_seen is True
    assert UserOut.model_validate(updated).tour_seen is True
    updated = run(w.auth.set_tour_seen(user_id=user.id, tour_seen=False))
    assert updated.tour_seen is False
    assert UserOut.model_validate(updated).tour_seen is False
