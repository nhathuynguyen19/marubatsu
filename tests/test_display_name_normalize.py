"""Tên hiển thị đăng ký/Admin tạo chuẩn hóa như đổi tên.

change_display_name gộp khoảng trắng + rỗng -> NULL + chặn ký
tự điều khiển, nhưng register/create_user_by_admin chỉ strip:
khoảng trắng bên trong nhiều lớp, tab/xuống dòng, ký tự điều
khiển và dạng NFD lọt nguyên văn vào users.name (hiện ở hồ
sơ/xếp hạng), cùng một tên nhìn thấy lưu hai dạng tùy đường.
"""

from __future__ import annotations

import unicodedata

import pytest

from app.services.errors import ValidationError
from tests.test_admin_accounts import _admin
from tests.world import World, run

PASSWORD = "MatKhau123!"


def test_register_name_collapsed_and_nfc():
    w = World()
    nfd = unicodedata.normalize("NFD", "Nguyễn Văn A")
    result = run(
        w.auth.register(
            email="ten@x.co",
            password=PASSWORD,
            name=f"  {nfd.replace(' ', '   \t\n ')}  ",
            consent=True,
        )
    )
    user = run(w.users.get_by_id(result.user_id))
    assert user.name == "Nguyễn Văn A"
    assert unicodedata.is_normalized("NFC", user.name)


def test_register_name_control_char_rejected_no_user():
    w = World()
    with pytest.raises(ValidationError):
        run(
            w.auth.register(
                email="dieu-khien@x.co",
                password=PASSWORD,
                name="Tên\x01xấu",
                consent=True,
            )
        )
    assert run(w.users.get_by_email("dieu-khien@x.co")) is None


def test_admin_create_name_collapsed_and_blank_none():
    w = World()
    admin = _admin(w)
    user = run(
        w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="moi-ten@x.co",
            password=PASSWORD,
            name="  Trần\t  Thị\nB  ",
        )
    )
    assert user.name == "Trần Thị B"
    blank = run(
        w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="trang-ten@x.co",
            password=PASSWORD,
            name=" \t\n ",
        )
    )
    assert blank.name is None


def test_admin_create_name_control_char_rejected():
    w = World()
    admin = _admin(w)
    with pytest.raises(ValidationError):
        run(
            w.auth.create_user_by_admin(
                admin_id=admin.id,
                email="xau-ten@x.co",
                password=PASSWORD,
                name="Tên\x7fxấu",
            )
        )
    assert run(w.users.get_by_email("xau-ten@x.co")) is None
