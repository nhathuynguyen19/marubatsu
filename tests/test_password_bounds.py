"""Kẹp biên mật khẩu schema In.

Tiếp nối #734/#735/#739/#742/#744: các trường mật khẩu còn trần độ
dài — chuỗi khổng lồ đi thẳng vào bcrypt (cost 11, semaphore 3) và
payload guard chỉ canh /sync + /feedback nên /auth không có trần body.

- Mật khẩu mới (đăng ký/đặt lại/đổi/Admin tạo): luật service đã chặn
  >72 byte (MAX_PASSWORD_BYTES), mật khẩu hợp lệ tối đa 72 ký tự nên
  trần schema 72 không loại mật khẩu đúng; luật độ phức tạp + 72 byte
  vẫn ở service như cũ.
- Mật khẩu hiện tại (đăng nhập/đổi/xóa tài khoản): trần rộng 256 ký
  tự chống payload khổng lồ, không khóa tài khoản cũ có mật khẩu
  dài hơn luật hiện hành (login không kiểm luật mật khẩu mới).
"""

import pytest
from pydantic import ValidationError

from app.schemas import (
    ChangePasswordIn,
    CreateUserIn,
    DeleteAccountIn,
    LoginIn,
    RegisterIn,
    ResetPasswordIn,
)

NEW_MAX = "Aa1!" + "x" * 68  # đúng 72 ký tự
CURRENT_MAX = "x" * 256


def test_new_password_capped_at_72_chars():
    with pytest.raises(ValidationError):
        RegisterIn(
            username="user1",
            email="a@example.com",
            password=NEW_MAX + "x",
            captcha="c",
            consent=True,
        )
    with pytest.raises(ValidationError):
        ResetPasswordIn(token="t" * 64, new_password=NEW_MAX + "x")
    with pytest.raises(ValidationError):
        ChangePasswordIn(
            current_password="old-password", new_password=NEW_MAX + "x"
        )
    with pytest.raises(ValidationError):
        CreateUserIn(email="a@example.com", password=NEW_MAX + "x")


def test_current_password_capped_at_256_chars():
    with pytest.raises(ValidationError):
        LoginIn(
            email="a@example.com",
            password=CURRENT_MAX + "x",
            captcha="c",
        )
    with pytest.raises(ValidationError):
        ChangePasswordIn(
            current_password=CURRENT_MAX + "x",
            new_password="Aa1!xxxx",
        )
    with pytest.raises(ValidationError):
        DeleteAccountIn(password=CURRENT_MAX + "x")


def test_valid_password_bounds_still_pass():
    assert len(NEW_MAX) == 72
    RegisterIn(
        username="user1",
        email="a@example.com",
        password=NEW_MAX,
        captcha="c",
        consent=True,
    )
    ResetPasswordIn(token="t" * 64, new_password=NEW_MAX)
    ChangePasswordIn(current_password=CURRENT_MAX, new_password=NEW_MAX)
    CreateUserIn(email="a@example.com", password=NEW_MAX)
    # Mật khẩu cũ dài hơn luật mới vẫn đăng nhập/xóa được.
    LoginIn(email="a@example.com", password=CURRENT_MAX, captcha="c")
    DeleteAccountIn(password=CURRENT_MAX)
