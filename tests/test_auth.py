"""Unit test AuthService — fake repository (Phần 3 §7).

Bao phủ Đ7 (hạn token), Đ8 (refresh riêng theo máy), Đ9 (BCrypt +
SHA-256), Đ14 (mật khẩu 8 ký tự, khóa 15 phút sau 5 lần sai), Đ15
(admin: role, khóa/mở, không tự khóa/tự hạ cấp, còn ít nhất 1
admin). Đ6 (xác minh email) đã bỏ 2026-12-10 — đăng ký xong đăng
nhập được ngay.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.models import User
from app.services.errors import (
    AccountLockedError,
    AuthenticationError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from tests.world import TEST_SECRET_KEY, World, run, utc

PASSWORD = "matkhau123"


def register_user(w: World, email: str, *, name: str = "Người dùng") -> User:
    """Đăng ký xong — trả về user (không còn bước xác minh)."""
    result = run(
        w.auth.register(email=email, password=PASSWORD, name=name)
    )
    assert result.user_id is not None and not result.already_exists
    user = run(w.users.get_by_id(result.user_id))
    assert user is not None
    return user


def seed_admin(w: World, email: str) -> User:
    """Admin có sẵn (đăng ký rồi gán role admin trực tiếp)."""
    user = register_user(w, email)
    user.role = "admin"
    return user


def login_ok(w: World, email: str, *, device: str | None = None):
    return run(
        w.auth.login(email=email, password=PASSWORD, device_label=device)
    )


# -- Đăng ký -----------------------------------------------------------------


def test_register_creates_user_usable_at_once():
    w = World()
    result = run(
        w.auth.register(
            email="  Huy@Example.com ", password=PASSWORD, name="Huy"
        )
    )
    assert result.user_id is not None
    assert result.email == "huy@example.com"  # chuẩn hóa lowercase
    assert not result.already_exists
    user = run(w.users.get_by_id(result.user_id))
    assert user is not None
    assert user.role == "user"
    assert user.is_activated is True
    assert user.password_hash != PASSWORD
    assert len(user.password_hash) == 60  # BCrypt — Đ9
    # Không gửi mail nào khi đăng ký — và đăng nhập được ngay.
    assert w.mailer.sent == []
    ok = run(w.auth.login(email="huy@example.com", password=PASSWORD))
    assert ok.user_id == result.user_id and ok.access_token


def test_register_short_password_rejected():
    w = World()
    with pytest.raises(ValidationError):
        run(w.auth.register(email="a@b.co", password="ngan", name="A"))


def test_register_bad_email_rejected():
    w = World()
    with pytest.raises(ValidationError):
        run(
            w.auth.register(
                email="khong-co-a-cong", password=PASSWORD, name="A"
            )
        )


def test_register_empty_name_rejected():
    w = World()
    with pytest.raises(ValidationError):
        run(
            w.auth.register(email="a@b.co", password=PASSWORD, name="   ")
        )


def test_register_existing_email_sends_notice_only():
    w = World()
    first = register_user(w, "trung@x.co")
    second = run(
        w.auth.register(
            email="trung@x.co", password="matkhau-khac", name="Khác"
        )
    )
    assert second.already_exists and second.user_id is None
    assert run(w.users.count()) == 1
    # Chỉ gửi email nhắc "đã tồn tại", không gửi mail nào khác.
    assert w.mailer.sent[-1].kind == "account_exists"
    assert w.mailer.sent[-1].email == "trung@x.co"
    assert first.id is not None


def test_short_secret_key_rejected():
    from app.services.auth import DefaultAuthService

    w = World()
    with pytest.raises(ValueError):
        DefaultAuthService(
            w.session,
            users=w.users,
            refresh_tokens=w.refresh_tokens,
            mailer=w.mailer,
            secret_key="ngan-qua",
        )


# -- Đăng nhập -------------------------------------------------------------------


def test_login_works_right_after_register():
    """Đ6 đã bỏ: đăng ký xong đăng nhập được ngay, không cần xác minh."""
    w = World()
    run(w.auth.register(email="chua@x.co", password=PASSWORD, name="Chưa"))
    ok = run(w.auth.login(email="chua@x.co", password=PASSWORD))
    assert ok.user_id is not None and ok.access_token
    assert run(w.refresh_tokens.count()) == 1  # đã cấp token


def test_login_wrong_password_and_unknown_email():
    w = World()
    register_user(w, "sai@x.co")
    with pytest.raises(AuthenticationError):
        run(w.auth.login(email="sai@x.co", password="sai-mat-khau"))
    assert w.attempts.failures("sai@x.co") == 1
    # Email chưa tồn tại: báo lỗi chung như sai mật khẩu (§7.3).
    with pytest.raises(AuthenticationError):
        run(w.auth.login(email="khong-co@x.co", password=PASSWORD))
    assert w.attempts.failures("khong-co@x.co") == 1


def test_login_lockout_after_5_failures():
    """Đ14: 5 lần sai liên tiếp → khóa 15 phút, hết khóa thì lại được."""
    w = World()
    register_user(w, "khoa@x.co")
    t0 = utc(2026, 12, 9)
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            run(
                w.auth.login(
                    email="khoa@x.co", password="sai", now=t0
                )
            )
    # Lần 6 — mật khẩu ĐÚNG vẫn bị chặn vì đang khóa.
    with pytest.raises(AccountLockedError):
        run(w.auth.login(email="khoa@x.co", password=PASSWORD, now=t0))
    # Sau 16 phút: khóa hết, đăng nhập lại được.
    ok = run(
        w.auth.login(
            email="khoa@x.co",
            password=PASSWORD,
            now=t0 + timedelta(minutes=16),
        )
    )
    assert ok.user_id is not None and ok.access_token


def test_login_success_resets_failure_count():
    w = World()
    register_user(w, "reset@x.co")
    t0 = utc(2026, 12, 9)
    for _ in range(4):
        with pytest.raises(AuthenticationError):
            run(
                w.auth.login(email="reset@x.co", password="sai", now=t0)
            )
    assert w.attempts.failures("reset@x.co") == 4
    run(w.auth.login(email="reset@x.co", password=PASSWORD, now=t0))
    assert w.attempts.failures("reset@x.co") == 0
    # Sai lại 4 lần nữa vẫn chưa khóa (đếm từ 0).
    for _ in range(4):
        with pytest.raises(AuthenticationError):
            run(
                w.auth.login(
                    email="reset@x.co",
                    password="sai",
                    now=t0 + timedelta(minutes=1),
                )
            )
    with pytest.raises(AuthenticationError):
        run(
            w.auth.login(
                email="reset@x.co",
                password="sai",
                now=t0 + timedelta(minutes=1),
            )
        )
    with pytest.raises(AccountLockedError):
        run(
            w.auth.login(
                email="reset@x.co",
                password=PASSWORD,
                now=t0 + timedelta(minutes=1),
            )
        )


def test_login_success_sets_last_login_at():
    w = World()
    user = register_user(w, "lan@x.co")
    assert user.last_login_at is None
    login_ok(w, "lan@x.co")
    fresh = run(w.users.get_by_id(user.id))
    assert fresh.last_login_at is not None


# -- Refresh / đăng xuất ---------------------------------------------------------


def test_refresh_old_token_grace_then_dies():
    """Grace period (anh chốt 10/12 16:49, 60 giây): mã cũ xoay tiếp
    được trong 60 giây, hết grace thì 401; mỗi mã cũ chỉ đổi được
    1 lần."""
    w = World()
    register_user(w, "grace@x.co")
    t0 = datetime.now(timezone.utc)
    first = run(w.auth.login(email="grace@x.co", password=PASSWORD, now=t0))
    second = run(w.auth.refresh(refresh_token=first.refresh_token, now=t0))
    assert second.refresh_token != first.refresh_token
    assert second.access_token != first.access_token
    assert second.roles == ["user"]
    # Mã cũ xoay tiếp được trong grace (30 giây sau).
    third = run(
        w.auth.refresh(
            refresh_token=first.refresh_token, now=t0 + timedelta(seconds=30)
        )
    )
    assert third.refresh_token != second.refresh_token
    assert third.refresh_token != first.refresh_token
    # Mã cũ đã đổi 1 lần thì chết luôn (dù vẫn trong grace của lần
    # xoay sau — mỗi mã cũ chỉ đổi được 1 lần).
    with pytest.raises(AuthenticationError):
        run(
            w.auth.refresh(
                refresh_token=first.refresh_token,
                now=t0 + timedelta(seconds=45),
            )
        )
    # Mã vừa bị thay thế (second) vẫn xoay tiếp được trong grace
    # của nó (hết grace lúc t0+90s).
    fourth = run(
        w.auth.refresh(
            refresh_token=second.refresh_token,
            now=t0 + timedelta(seconds=45),
        )
    )
    assert fourth.refresh_token != third.refresh_token
    # Hết grace (200 giây sau, previous hết hạn lúc t0+105s) thì
    # mã cũ 401.
    with pytest.raises(AuthenticationError):
        run(
            w.auth.refresh(
                refresh_token=third.refresh_token,
                now=t0 + timedelta(seconds=200),
            )
        )
    # Token hiện tại vẫn sống sau grace.
    fifth = run(
        w.auth.refresh(
            refresh_token=fourth.refresh_token,
            now=t0 + timedelta(seconds=200),
        )
    )
    assert fifth.refresh_token != fourth.refresh_token


def test_refresh_expired_and_unknown():
    w = World()
    register_user(w, "hethan@x.co")
    login = login_ok(w, "hethan@x.co")
    future = datetime.now(timezone.utc) + timedelta(days=8)
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=login.refresh_token, now=future))
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token="a" * 64))


def test_refresh_reads_fresh_role():
    """Đ15: đổi role có hiệu lực chậm nhất ở lần refresh sau."""
    w = World()
    admin = seed_admin(w, "admin@x.co")
    user = register_user(w, "len@x.co")
    login = login_ok(w, "len@x.co")
    claims = w.auth.decode_access_token(token=login.access_token)
    assert claims.roles == ["user"]
    run(
        w.auth.set_user_role(
            admin_id=admin.id, user_id=user.id, role="admin"
        )
    )
    refreshed = run(w.auth.refresh(refresh_token=login.refresh_token))
    assert refreshed.roles == ["admin"]
    claims = w.auth.decode_access_token(token=refreshed.access_token)
    assert claims.roles == ["admin"]


def test_logout_revokes_only_one_device():
    w = World()
    register_user(w, "may@x.co")
    laptop = login_ok(w, "may@x.co", device="Laptop")
    phone = login_ok(w, "may@x.co", device="Điện thoại")
    run(w.auth.logout(refresh_token=laptop.refresh_token))
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=laptop.refresh_token))
    # Máy còn lại vẫn refresh được.
    ok = run(w.auth.refresh(refresh_token=phone.refresh_token))
    assert ok.access_token


def test_logout_everywhere():
    w = World()
    user = register_user(w, "moi@x.co")
    first = login_ok(w, "moi@x.co", device="Laptop")
    second = login_ok(w, "moi@x.co", device="Điện thoại")
    count = run(w.auth.logout_everywhere(user_id=user.id))
    assert count == 2
    for token in (first.refresh_token, second.refresh_token):
        with pytest.raises(AuthenticationError):
            run(w.auth.refresh(refresh_token=token))


# -- Quên / đặt lại / đổi mật khẩu ------------------------------------------------


def test_request_reset_unknown_email_is_silent():
    w = World()
    run(w.auth.request_password_reset(email="khong-co@x.co"))
    assert w.mailer.sent == []


def test_reset_password_flow():
    w = World()
    user = register_user(w, "quen@x.co")
    login_ok(w, "quen@x.co")
    run(w.auth.request_password_reset(email="quen@x.co"))
    mail = w.mailer.sent[-1]
    assert mail.kind == "password_reset"
    token = mail.token
    fresh = run(w.users.get_by_id(user.id))
    assert fresh.reset_password_token_hash is not None
    assert fresh.reset_password_token_expired_at is not None
    # Dùng link 1 lần: đặt mật khẩu mới xong thì link cũ hết tác dụng.
    run(w.auth.reset_password(token=token, new_password="matkhau-moi-1"))
    with pytest.raises(AuthenticationError):
        run(
            w.auth.reset_password(token=token, new_password="matkhau-moi-2")
        )
    # Đăng nhập bằng mật khẩu mới được, mật khẩu cũ không được.
    new_login = run(
        w.auth.login(email="quen@x.co", password="matkhau-moi-1")
    )
    assert new_login.access_token
    with pytest.raises(AuthenticationError):
        run(w.auth.login(email="quen@x.co", password=PASSWORD))
    # Hash reset đã xóa.
    fresh = run(w.users.get_by_id(user.id))
    assert fresh.reset_password_token_hash is None


def test_reset_password_expired():
    w = World()
    register_user(w, "het1h@x.co")
    run(w.auth.request_password_reset(email="het1h@x.co"))
    token = w.mailer.sent[-1].token
    future = datetime.now(timezone.utc) + timedelta(hours=2)
    with pytest.raises(AuthenticationError):
        run(
            w.auth.reset_password(token=token, new_password="matkhau-moi-1", now=future)
        )


def test_reset_password_revokes_all_refresh_tokens():
    w = World()
    register_user(w, "thuhoi@x.co")
    login = login_ok(w, "thuhoi@x.co")
    run(w.auth.request_password_reset(email="thuhoi@x.co"))
    token = w.mailer.sent[-1].token
    run(w.auth.reset_password(token=token, new_password="matkhau-moi-1"))
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=login.refresh_token))


def test_change_password():
    w = World()
    user = register_user(w, "doi@x.co")
    login = login_ok(w, "doi@x.co")
    with pytest.raises(AuthenticationError):
        run(
            w.auth.change_password(
                user_id=user.id,
                current_password="sai",
                new_password="matkhau-moi-1",
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.auth.change_password(
                user_id=user.id,
                current_password=PASSWORD,
                new_password="ngan",
            )
        )
    run(
        w.auth.change_password(
            user_id=user.id,
            current_password=PASSWORD,
            new_password="matkhau-moi-1",
        )
    )
    # Refresh token cũ bị thu hồi (§7.5).
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=login.refresh_token))
    new_login = run(
        w.auth.login(email="doi@x.co", password="matkhau-moi-1")
    )
    assert new_login.access_token


# -- Quản trị user (Đ15) ------------------------------------------------------------


def test_admin_list_users_requires_admin():
    w = World()
    admin = seed_admin(w, "admin@x.co")
    user = register_user(w, "thuong@x.co")
    with pytest.raises(ForbiddenError):
        run(w.auth.list_users(admin_id=user.id))
    rows = run(w.auth.list_users(admin_id=admin.id))
    assert {u.email for u in rows} == {"admin@x.co", "thuong@x.co"}


def test_admin_promote_and_demote():
    w = World()
    admin = seed_admin(w, "admin@x.co")
    user = register_user(w, "len2@x.co")
    promoted = run(
        w.auth.set_user_role(
            admin_id=admin.id, user_id=user.id, role="admin"
        )
    )
    assert promoted.role == "admin"
    demoted = run(
        w.auth.set_user_role(
            admin_id=admin.id, user_id=user.id, role="user"
        )
    )
    assert demoted.role == "user"
    with pytest.raises(ValidationError):
        run(
            w.auth.set_user_role(
                admin_id=admin.id, user_id=user.id, role="superuser"
            )
        )
    with pytest.raises(NotFoundError):
        run(
            w.auth.set_user_role(
                admin_id=admin.id,
                user_id=uuid.uuid4(),
                role="admin",
            )
        )


def test_admin_cannot_demote_or_lock_self():
    w = World()
    admin = seed_admin(w, "admin@x.co")
    with pytest.raises(ForbiddenError):
        run(
            w.auth.set_user_role(
                admin_id=admin.id, user_id=admin.id, role="user"
            )
        )
    with pytest.raises(ForbiddenError):
        run(
            w.auth.set_user_activated(
                admin_id=admin.id, user_id=admin.id, is_activated=False
            )
        )


def test_admin_lock_revokes_tokens_and_blocks_login():
    w = World()
    admin = seed_admin(w, "admin@x.co")
    user = register_user(w, "khoa@x.co")
    login = login_ok(w, "khoa@x.co")
    locked = run(
        w.auth.set_user_activated(
            admin_id=admin.id, user_id=user.id, is_activated=False
        )
    )
    assert locked.is_activated is False
    # Refresh token bị thu hồi ngay.
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=login.refresh_token))
    # Không đăng nhập được nữa.
    with pytest.raises(AccountLockedError):
        run(w.auth.login(email="khoa@x.co", password=PASSWORD))
    # Mở lại thì đăng nhập được.
    run(
        w.auth.set_user_activated(
            admin_id=admin.id, user_id=user.id, is_activated=True
        )
    )
    ok = run(w.auth.login(email="khoa@x.co", password=PASSWORD))
    assert ok.access_token


def test_admin_demote_second_admin_keeps_one_admin():
    """Hạ cấp admin khi còn admin khác thì được (luôn còn ít nhất 1)."""
    w = World()
    admin_a = seed_admin(w, "a@x.co")
    admin_b = seed_admin(w, "b@x.co")
    demoted = run(
        w.auth.set_user_role(
            admin_id=admin_a.id, user_id=admin_b.id, role="user"
        )
    )
    assert demoted.role == "user"
    admins = [
        u for u in run(w.auth.list_users(admin_id=admin_a.id))
        if u.role == "admin"
    ]
    assert [u.email for u in admins] == ["a@x.co"]


# -- Access JWT -------------------------------------------------------------------


def test_decode_access_token_claims():
    w = World()
    user = register_user(w, "jwt@x.co")
    login = login_ok(w, "jwt@x.co")
    claims = w.auth.decode_access_token(token=login.access_token)
    assert claims.user_id == user.id
    assert claims.roles == ["user"]
    assert (
        claims.expires_at - claims.issued_at
    ) == timedelta(minutes=15)  # Đ7
    # Token bị sửa thì từ chối.
    with pytest.raises(AuthenticationError):
        w.auth.decode_access_token(token=login.access_token + "x")
    # Token hết hạn thì từ chối.
    from app.services.auth import create_access_token

    expired = create_access_token(
        user_id=user.id,
        role="user",
        secret_key=TEST_SECRET_KEY,
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    with pytest.raises(AuthenticationError):
        w.auth.decode_access_token(token=expired)
