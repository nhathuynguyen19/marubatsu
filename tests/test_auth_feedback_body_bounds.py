"""Kẹp biên body auth / tài khoản / feedback theo cột DB.

Tiếp nối #734/#735/#739/#742: schema In auth/tài khoản/feedback còn
trần — email String(254), username String(30), name String(100),
role String(10), device_label String(100), feedback type/status
String(20) đi thẳng xuống Postgres thành lỗi cột 500 thay vì 422;
token refresh/reset là hex 64 ký tự, captcha ALTCHA là payload
base64, admin_reply là Text — cả ba không trần nhận payload khổng lồ.
Validate enum role/type/status và luật mật khẩu vẫn ở service như cũ
(không đổi mã lỗi); biên hợp lệ thật vẫn qua.
"""

import pytest
from pydantic import ValidationError

from app.schemas import (
    ChangeDisplayNameIn,
    ChangeUsernameIn,
    CreateUserIn,
    FeedbackCreateIn,
    FeedbackUpdateIn,
    ForgotPasswordIn,
    LoginIn,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    SetRoleIn,
)

EMAIL_254 = "a" * 242 + "@example.com"  # đúng 254 ký tự


def test_account_string_fields_match_db_columns():
    assert len(EMAIL_254) == 254
    with pytest.raises(ValidationError):
        ChangeUsernameIn(username="x" * 31)
    with pytest.raises(ValidationError):
        ChangeDisplayNameIn(name="x" * 101)
    with pytest.raises(ValidationError):
        ForgotPasswordIn(email="x" * 255)
    with pytest.raises(ValidationError):
        CreateUserIn(
            email="x" * 255, password="matkhau123"
        )
    with pytest.raises(ValidationError):
        CreateUserIn(
            email="a@example.com",
            password="matkhau123",
            name="x" * 101,
        )
    with pytest.raises(ValidationError):
        CreateUserIn(
            email="a@example.com",
            password="matkhau123",
            username="x" * 31,
        )
    with pytest.raises(ValidationError):
        CreateUserIn(
            email="a@example.com",
            password="matkhau123",
            role="x" * 11,
        )
    with pytest.raises(ValidationError):
        SetRoleIn(role="x" * 11)
    # Đúng trần cột vẫn qua.
    assert ChangeUsernameIn(username="x" * 30).username
    assert ChangeDisplayNameIn(name="x" * 100).name
    assert ForgotPasswordIn(email=EMAIL_254).email == EMAIL_254
    ok = CreateUserIn(
        email=EMAIL_254,
        password="matkhau123",
        name="x" * 100,
        username="x" * 30,
        role="admin",
    )
    assert ok.role == "admin"


def test_register_login_fields_bounded():
    base = {
        "username": "huy_nguyen",
        "email": "a@example.com",
        "password": "matkhau123",
        "captcha": "payload-base64",
        "consent": True,
    }
    with pytest.raises(ValidationError):
        RegisterIn(**{**base, "username": "x" * 31})
    with pytest.raises(ValidationError):
        RegisterIn(**{**base, "email": "x" * 255})
    with pytest.raises(ValidationError):
        RegisterIn(**{**base, "name": "x" * 101})
    with pytest.raises(ValidationError):
        RegisterIn(**{**base, "captcha": "x" * 4097})
    with pytest.raises(ValidationError):
        LoginIn(
            email="x" * 255, password="matkhau123", captcha="p"
        )
    with pytest.raises(ValidationError):
        LoginIn(
            email="a@example.com",
            password="matkhau123",
            device_label="x" * 101,
            captcha="p",
        )
    with pytest.raises(ValidationError):
        LoginIn(
            email="a@example.com",
            password="matkhau123",
            captcha="x" * 4097,
        )
    # Giá trị thật vẫn qua: device_label frontend gửi 'web'.
    ok = RegisterIn(**{**base, "email": EMAIL_254, "name": "x" * 100})
    assert ok.consent is True
    login = LoginIn(
        email="a@example.com",
        password="matkhau123",
        device_label="web",
        captcha="x" * 4096,
    )
    assert login.device_label == "web"


def test_token_fields_bounded():
    # Token thật là hex 64 ký tự (TOKEN_BYTES=32); trần 128 còn dư.
    with pytest.raises(ValidationError):
        RefreshIn(refresh_token="x" * 129)
    with pytest.raises(ValidationError):
        ResetPasswordIn(
            token="x" * 129, new_password="matkhau123"
        )
    assert RefreshIn(refresh_token="a" * 64).refresh_token
    assert ResetPasswordIn(
        token="a" * 64, new_password="matkhau123"
    ).token


def test_feedback_fields_bounded():
    with pytest.raises(ValidationError):
        FeedbackCreateIn(type="x" * 21, content="góp ý")
    with pytest.raises(ValidationError):
        FeedbackUpdateIn(status="x" * 21)
    with pytest.raises(ValidationError):
        FeedbackUpdateIn(admin_reply="x" * 5001)
    # Enum hợp lệ + đúng trần vẫn qua; enum sai ngắn vẫn để service
    # trả mã lỗi cũ nên schema không chặn ở đây.
    assert FeedbackCreateIn(type="bug", content="lỗi").type == "bug"
    assert FeedbackUpdateIn(status="resolved").status == "resolved"
    assert FeedbackUpdateIn(admin_reply="x" * 5000).admin_reply
