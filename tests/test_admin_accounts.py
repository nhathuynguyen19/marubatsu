"""Test Admin tài khoản — tạo tài khoản + xóa mềm (World/fakes).

Mang từ cây VM (batch Admin CRUD), chuyển thể cho dev: đăng ký trên
dev bắt buộc consent=True (PR #18) và đăng nhập CHẶN khi chưa xác
minh email (Đ6 đảo lại) nên helper đăng ký phải xác minh qua link
trong mail trước khi dùng user đó.

Hướng (a) — anh duyệt 11/12 ~06:44: admin tạo tài khoản thì đánh
dấu xác minh email ngay (email_verified_at = now), tài khoản đăng
nhập được luôn, không cần gửi mail xác minh.
"""

from __future__ import annotations

import pytest

from app.models import User
from app.services.errors import (
    AuthenticationError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from tests.world import World, run, seed_basic

TEST_PASSWORD = "Password123!"


def _register(w: World, email: str) -> User:
    """Đăng ký thường + xác minh qua link trong mail (dev yêu cầu
    consent + đăng nhập chặn khi chưa xác minh)."""
    result = run(
        w.auth.register(
            email=email, password=TEST_PASSWORD, name="Người dùng",
            consent=True,
        )
    )
    assert result.user_id is not None
    user = run(w.users.get_by_id(result.user_id))
    assert user is not None
    token = w.mailer.sent[-1].token
    assert token is not None
    verified = run(w.auth.verify_email(token=token))
    assert verified.email_verified_at is not None
    return verified


def _admin(w: World) -> User:
    user = _register(w, "admin@x.co")
    user.role = "admin"
    return user


def test_create_user_by_admin_ok():
    w = World()
    admin = _admin(w)
    user = run(
        w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="moi@x.co",
            password=TEST_PASSWORD,
            name="Người mới",
        )
    )
    assert user.email == "moi@x.co"
    assert user.role == "user"
    assert user.is_activated is True
    # Hướng (a): admin tạo xong đã xác minh ngay.
    assert user.email_verified_at is not None
    # Đăng nhập được ngay bằng mật khẩu admin đặt.
    login = run(
        w.auth.login(email="moi@x.co", password=TEST_PASSWORD)
    )
    assert login.user_id == user.id


def test_create_user_by_admin_marks_verified_immediately():
    """Hướng (a) — đối chiếu 2 đường: admin tạo → đã xác minh ngay,
    đăng nhập được luôn; đăng ký thường → chưa xác minh, đăng nhập
    bị chặn (giữ hành vi cũ, Đ6 đảo lại)."""
    w = World()
    admin = _admin(w)
    created = run(
        w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="moi@x.co",
            password=TEST_PASSWORD,
            name="Người mới",
        )
    )
    assert created.email_verified_at is not None
    login = run(
        w.auth.login(email="moi@x.co", password=TEST_PASSWORD)
    )
    assert login.user_id == created.id
    # Đăng ký thường vẫn chưa xác minh + đăng nhập bị chặn.
    result = run(
        w.auth.register(
            email="thuong@x.co", password=TEST_PASSWORD,
            name="Người thường", consent=True,
        )
    )
    assert result.user_id is not None
    regular = run(w.users.get_by_id(result.user_id))
    assert regular is not None
    assert regular.email_verified_at is None
    with pytest.raises(AuthenticationError, match="chưa xác minh"):
        run(w.auth.login(email="thuong@x.co", password=TEST_PASSWORD))


def test_create_user_by_admin_role_admin():
    w = World()
    admin = _admin(w)
    user = run(
        w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="admin2@x.co",
            password=TEST_PASSWORD,
            name="Admin 2",
            role="admin",
        )
    )
    assert user.role == "admin"
    assert user.email_verified_at is not None


def test_create_user_by_admin_guards():
    w = World()
    admin = _admin(w)
    user = _register(w, "thuong@x.co")
    with pytest.raises(ForbiddenError):
        run(
            w.auth.create_user_by_admin(
                admin_id=user.id,
                email="moi@x.co",
                password=TEST_PASSWORD,
                name="Người mới",
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.auth.create_user_by_admin(
                admin_id=admin.id,
                email="thuong@x.co",
                password=TEST_PASSWORD,
                name="Trùng email",
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.auth.create_user_by_admin(
                admin_id=admin.id,
                email="moi@x.co",
                password=TEST_PASSWORD,
                name="Role sai",
                role="super",
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.auth.create_user_by_admin(
                admin_id=admin.id,
                email="moi@x.co",
                password="ngan",
                name="Mật khẩu ngắn",
            )
        )


def test_admin_list_users_pagination_and_hidden_deleted():
    """list_users trên dev: trả list (không envelope/lọc như VM),
    phân trang offset/limit, tài khoản đã xóa mềm không hiện."""
    w = World()
    admin = _admin(w)
    user = _register(w, "thuong@x.co")
    rows = run(w.auth.list_users(admin_id=admin.id))
    assert {u.email for u in rows} == {"admin@x.co", "thuong@x.co"}
    page = run(w.auth.list_users(admin_id=admin.id, limit=1, offset=1))
    assert len(page) == 1
    with pytest.raises(ForbiddenError):
        run(w.auth.list_users(admin_id=user.id))
    # Xóa mềm user rồi thì không còn trong danh sách.
    run(w.auth.delete_user_by_admin(admin_id=admin.id, user_id=user.id))
    rows = run(w.auth.list_users(admin_id=admin.id))
    assert {u.email for u in rows} == {"admin@x.co"}


def test_delete_user_by_admin_soft_deletes_user_and_custom_words():
    w = seed_basic()
    admin = _admin(w)
    user = _register(w, "thuong@x.co")
    cw = w.custom_word(user.id, w.lesson_a1_l1, "あさ", "あさ", "buổi sáng")
    # Đăng nhập 1 lần để có refresh token, rồi xóa.
    run(w.auth.login(email="thuong@x.co", password=TEST_PASSWORD))
    deleted = run(
        w.auth.delete_user_by_admin(admin_id=admin.id, user_id=user.id)
    )
    assert deleted.is_deleted is True
    assert deleted.is_activated is False
    cw_after = run(w.custom_words.get_by_id(cw.id, include_deleted=True))
    assert cw_after is not None and cw_after.is_deleted is True
    # Không còn thấy trong danh sách admin, không đăng nhập được nữa.
    rows = run(w.auth.list_users(admin_id=admin.id))
    assert len(rows) == 1
    assert all(u.id != user.id for u in rows)
    with pytest.raises(AuthenticationError):
        run(w.auth.login(email="thuong@x.co", password=TEST_PASSWORD))


def test_delete_user_by_admin_guards():
    from uuid import uuid4

    w = World()
    admin_a = _admin(w)
    admin_b = _register(w, "admin2@x.co")
    admin_b.role = "admin"
    user = _register(w, "thuong@x.co")
    # Không tự xóa mình.
    with pytest.raises(ForbiddenError):
        run(
            w.auth.delete_user_by_admin(
                admin_id=admin_a.id, user_id=admin_a.id
            )
        )
    # User thường không xóa được ai.
    with pytest.raises(ForbiddenError):
        run(
            w.auth.delete_user_by_admin(
                admin_id=user.id, user_id=admin_b.id
            )
        )
    # Không tìm thấy.
    with pytest.raises(NotFoundError):
        run(
            w.auth.delete_user_by_admin(
                admin_id=admin_a.id, user_id=uuid4()
            )
        )
    # Xóa admin khi còn admin khác thì được; sau đó admin_a là admin
    # duy nhất — tự xóa mình vẫn bị chặn (rào tự-xóa chạy trước rào
    # admin-cuối; rào admin-cuối trong code là phòng thủ sau).
    run(
        w.auth.delete_user_by_admin(
            admin_id=admin_a.id, user_id=admin_b.id
        )
    )
    with pytest.raises(ForbiddenError):
        run(
            w.auth.delete_user_by_admin(
                admin_id=admin_a.id, user_id=admin_a.id
            )
        )
    # Xóa user thường rồi xóa nữa -> lỗi (đã xóa rồi).
    run(w.auth.delete_user_by_admin(admin_id=admin_a.id, user_id=user.id))
    with pytest.raises(ValidationError):
        run(
            w.auth.delete_user_by_admin(
                admin_id=admin_a.id, user_id=user.id
            )
        )
