"""Test đăng ký username — Chủ tịch chốt 11/12.

Regex A-Za-z0-9_. dài 3-30, bắt đầu chữ/số, phân biệt hoa
thường (Chủ tịch đính chính 11/12: Huy/huy khác nhau); trùng
đúng hoa thường -> UsernameTakenError (422 username_taken).
Tên hiển thị không bắt buộc (name NULL).
"""

from __future__ import annotations

import pytest

from app.schemas import RegisterIn, UserOut
from app.services.errors import UsernameTakenError, ValidationError
from tests.world import run, seed_basic

PASSWORD = "MatKhau123"


def _register(w, email, username=None, name=None):
    return run(
        w.auth.register(
            email=email,
            password=PASSWORD,
            name=name,
            username=username,
            consent=True,
        )
    )


def test_register_with_username_and_no_name():
    w = seed_basic()
    res = _register(w, "huy@example.com", username="huy.nguyen_19")
    user = run(w.users.get_by_id(res.user_id))
    assert user.username == "huy.nguyen_19"
    assert user.name is None
    out = UserOut.model_validate(user)
    assert out.username == "huy.nguyen_19" and out.name is None


def test_register_username_case_sensitive():
    w = seed_basic()
    _register(w, "a@example.com", username="Huy")
    # Phân biệt hoa thường: huy là username khác, đăng ký được.
    _register(w, "b@example.com", username="huy")
    with pytest.raises(UsernameTakenError):
        _register(w, "c@example.com", username="Huy")
    found = run(w.users.get_by_username("Huy"))
    assert found is not None and found.email == "a@example.com"
    found = run(w.users.get_by_username("huy"))
    assert found is not None and found.email == "b@example.com"


@pytest.mark.parametrize(
    "username",
    ["ab", "a" * 31, ".huy", "_huy", "huy-nguyen", "huy nguyen",
     "huy!", "huy@", ""],
)
def test_register_username_invalid_format(username):
    w = seed_basic()
    with pytest.raises(ValidationError):
        _register(w, "x@example.com", username=username)


@pytest.mark.parametrize("username", ["abc", "1abc", "a.b_c9", "Huy.Nguyen_19", "a" * 30])
def test_register_username_valid_format(username):
    w = seed_basic()
    res = _register(w, f"{username}@example.com", username=username)
    user = run(w.users.get_by_id(res.user_id))
    assert user.username == username


def test_register_without_username_derives_from_email():
    # Caller nội bộ/cũ không truyền username: suy từ email, trùng
    # thì hậu tố _2 (API đăng ký bắt buộc truyền qua RegisterIn).
    w = seed_basic()
    first = _register(w, "huy.nguyen@example.com")
    second = _register(w, "huy.nguyen@other.com")
    u1 = run(w.users.get_by_id(first.user_id))
    u2 = run(w.users.get_by_id(second.user_id))
    assert u1.username == "huy.nguyen"
    assert u2.username == "huy.nguyen_2"


def test_register_in_requires_username():
    with pytest.raises(Exception):
        RegisterIn(
            email="a@example.com", password=PASSWORD,
            captcha="x", consent=True,
        )
    body = RegisterIn(
        username="huy.nguyen", email="a@example.com",
        password=PASSWORD, name=None, captcha="x", consent=True,
    )
    assert body.username == "huy.nguyen" and body.name is None
