"""Test TokenOut kèm user UserOut — login/refresh khỏi gọi /auth/me."""

from __future__ import annotations

from app.routers.auth import _token_out
from tests.world import run, seed_basic


def _registered_verified(w, email="user@test.local"):
    res = run(
        w.auth.register(
            email=email, password="MatKhau123!", name="Người Dùng",
            consent=True,
        )
    )
    user = run(w.users.get_by_email(email))
    assert user is not None and res.user_id == user.id
    token = w.mailer.sent[-1].token
    assert token is not None
    run(w.auth.verify_email(token=token))
    return user


def test_login_result_and_token_out_carry_user():
    w = seed_basic()
    user = _registered_verified(w)
    result = run(
        w.auth.login(email="user@test.local", password="MatKhau123!")
    )
    assert result.user.id == user.id
    out = _token_out(result)
    assert out.user.id == user.id
    assert out.user.email == "user@test.local"
    assert out.user.name == "Người Dùng"
    assert out.user.role == "user"
    assert out.user_id == user.id and out.roles == ["user"]


def test_refresh_result_and_token_out_carry_user():
    w = seed_basic()
    user = _registered_verified(w)
    login = run(
        w.auth.login(email="user@test.local", password="MatKhau123!")
    )
    result = run(w.auth.refresh(refresh_token=login.refresh_token))
    assert result.user.id == user.id
    out = _token_out(result)
    assert out.user.email == "user@test.local"
    assert out.refresh_token != login.refresh_token
