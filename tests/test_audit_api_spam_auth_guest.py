"""Audit API spam đợt 2 — auth/guest (Chủ tịch 22:12 15/12/2026).

Exact-sequence các đường lọt sau đợt 0/1:
- resend-verification không cooldown theo email → mail bomb đổi IP.
- register trùng email gửi mail nhắc mỗi lần → mail bomb đổi IP.
- change-password brute mật khẩu hiện tại không khóa theo user.
- refresh xoay vô hạn theo một dòng (ghi DB + audit mỗi lần).
- reset-password không giới hạn riêng (dò token theo IP).
- LoginAttemptTracker hết khóa không reset bộ đếm + bộ nhớ phình.
Không spam production: World giả + TestClient, dữ liệu giả.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.services.errors import (
    AccountLockedError,
    AuthenticationError,
    EmailTakenError,
    RateLimitedError,
    ValidationError,
)
from tests.world import World, run, utc

PASSWORD = "MatKhau123!"


def _register(w: World, email: str, *, verify: bool = True):
    res = run(
        w.auth.register(
            email=email, password=PASSWORD, name="Test", consent=True
        )
    )
    user = run(w.users.get_by_id(res.user_id))
    if verify:
        run(w.auth.verify_email(token=w.mailer.sent[-1].token))
    return user


def test_resend_verification_cooldown_per_email():
    w = World()
    _register(w, "bom@x.co", verify=False)
    t0 = utc(2026, 12, 15)
    run(w.auth.resend_verification(email="bom@x.co", now=t0))
    assert len(w.mailer.sent) == 2
    # Lần 2 trong 2 phút (dù đổi IP — service không thấy IP): chặn,
    # không gửi thêm mail.
    with pytest.raises(ValidationError, match="2 phút"):
        run(w.auth.resend_verification(email="bom@x.co", now=t0))
    assert len(w.mailer.sent) == 2
    # Email chưa có tài khoản cũng chặn giống nhau (không lộ tồn tại).
    run(w.auth.resend_verification(email="la@x.co", now=t0))
    with pytest.raises(ValidationError, match="2 phút"):
        run(w.auth.resend_verification(email="la@x.co", now=t0))
    # Hết 2 phút: gửi lại được.
    run(
        w.auth.resend_verification(
            email="bom@x.co", now=t0 + timedelta(minutes=2)
        )
    )
    assert len(w.mailer.sent) == 3


def test_register_duplicate_notice_mail_cooldown():
    w = World()
    _register(w, "trung@x.co")
    t0 = utc(2026, 12, 15)
    for _ in range(3):
        with pytest.raises(EmailTakenError):
            run(
                w.auth.register(
                    email="trung@x.co",
                    password=PASSWORD,
                    name="Spam",
                    consent=True,
                    now=t0,
                )
            )
    notices = [m for m in w.mailer.sent if m.kind == "account_exists"]
    assert len(notices) == 1
    # Hết cooldown: nhắc lại được đúng 1 lần nữa.
    with pytest.raises(EmailTakenError):
        run(
            w.auth.register(
                email="trung@x.co",
                password=PASSWORD,
                name="Spam",
                consent=True,
                now=t0 + timedelta(minutes=2),
            )
        )
    notices = [m for m in w.mailer.sent if m.kind == "account_exists"]
    assert len(notices) == 2


def test_change_password_brute_force_locked_per_user():
    w = World()
    user = _register(w, "brute@x.co")
    t0 = utc(2026, 12, 15)
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            run(
                w.auth.change_password(
                    user_id=user.id,
                    current_password="sai-mat-khau",
                    new_password="MatKhauMoi123!",
                    now=t0,
                )
            )
    # Đã khóa: mật khẩu đúng cũng bị chặn trong 15 phút.
    with pytest.raises(AccountLockedError):
        run(
            w.auth.change_password(
                user_id=user.id,
                current_password=PASSWORD,
                new_password="MatKhauMoi123!",
                now=t0,
            )
        )
    # Hết khóa: đổi được.
    run(
        w.auth.change_password(
            user_id=user.id,
            current_password=PASSWORD,
            new_password="MatKhauMoi123!",
            now=t0 + timedelta(minutes=16),
        )
    )


def test_refresh_rotation_capped_per_row():
    w = World()
    _register(w, "xoay@x.co")
    t0 = utc(2026, 12, 15)
    login = run(w.auth.login(email="xoay@x.co", password=PASSWORD, now=t0))
    token = login.refresh_token
    for _ in range(30):
        token = run(w.auth.refresh(refresh_token=token, now=t0)).refresh_token
    with pytest.raises(RateLimitedError):
        run(w.auth.refresh(refresh_token=token, now=t0))
    # Hết cửa sổ 15 phút: xoay tiếp được bằng token hiện hành.
    result = run(
        w.auth.refresh(
            refresh_token=token, now=t0 + timedelta(minutes=16)
        )
    )
    assert result.refresh_token != token


def test_login_lock_expiry_resets_failure_count():
    w = World()
    _register(w, "khoa@x.co")
    t0 = utc(2026, 12, 15)
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            run(
                w.auth.login(
                    email="khoa@x.co", password="sai-mat-khau", now=t0
                )
            )
    with pytest.raises(AccountLockedError):
        run(w.auth.login(email="khoa@x.co", password=PASSWORD, now=t0))
    t1 = t0 + timedelta(minutes=16)
    # Hết khóa: sai 1 lần không khóa lại ngay (bộ đếm đã reset),
    # mật khẩu đúng đăng nhập được.
    with pytest.raises(AuthenticationError):
        run(w.auth.login(email="khoa@x.co", password="sai-mat-khau", now=t1))
    result = run(w.auth.login(email="khoa@x.co", password=PASSWORD, now=t1))
    assert result.access_token


def test_reset_password_rate_limited_per_ip():
    from app.main import app
    from app.routers import deps as deps_mod

    w = World()
    app.dependency_overrides[deps_mod.get_auth_service] = lambda: w.auth
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            for i in range(10):
                r = client.post(
                    "/auth/reset-password",
                    json={
                        "token": f"token-gia-{i}",
                        "new_password": "MatKhau123!",
                    },
                )
                assert r.status_code == 401, r.text
            r = client.post(
                "/auth/reset-password",
                json={
                    "token": "token-gia-10",
                    "new_password": "MatKhau123!",
                },
            )
            assert r.status_code == 429, r.text
            assert r.json()["code"] == "rate_limited"
            assert r.headers.get("Retry-After") == "900"
    finally:
        app.dependency_overrides.clear()
