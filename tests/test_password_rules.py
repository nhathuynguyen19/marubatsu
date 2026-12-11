"""Luật mật khẩu mới, mật khẩu cũ vẫn đăng nhập."""

from __future__ import annotations

import pytest

from app.services.errors import ValidationError
from app.services.auth import _validate_password


def test_password_rules_missing_listed():
    with pytest.raises(ValidationError) as exc:
        _validate_password("abc")
    message = str(exc.value)
    for missing in ("8 ký tự", "số", "chữ hoa", "ký tự đặc biệt"):
        assert missing in message
    _validate_password("MatKhau123!")
