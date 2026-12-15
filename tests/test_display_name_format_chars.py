"""Tên hiển thị chứa ký tự định dạng vô hình/bidi.

#840 chặn ký tự điều khiển C0/DEL trong _clean_display_name
dùng chung register/Admin tạo/đổi tên, nhưng ký tự định dạng
Unicode (category Cf: U+200B zero-width, U+FEFF, U+202E bidi
override, U+2066 isolate) vẫn lọt vào users.name. Tên hiện ở
hồ sơ/xếp hạng nên hai tên nhìn giống hệt nhau lưu khác nhau,
bidi override còn đảo chiều hiển thị phần tên còn lại.
"""

from __future__ import annotations

import pytest

from app.services.errors import ValidationError
from tests.test_admin_accounts import _admin
from tests.world import World, run

PASSWORD = "MatKhau123!"


@pytest.mark.parametrize(
    "bad",
    ["Admin\u200b", "Tên\ufeffxấu", "Tên\u202exấu", "Tên\u2066xấu"],
)
def test_register_name_format_char_rejected_no_user(bad):
    w = World()
    with pytest.raises(ValidationError):
        run(
            w.auth.register(
                email="dinh-dang@x.co",
                password=PASSWORD,
                name=bad,
                consent=True,
            )
        )
    assert run(w.users.get_by_email("dinh-dang@x.co")) is None


def test_admin_create_and_change_name_format_char_rejected():
    w = World()
    admin = _admin(w)
    with pytest.raises(ValidationError):
        run(
            w.auth.create_user_by_admin(
                admin_id=admin.id,
                email="moi-dinh-dang@x.co",
                password=PASSWORD,
                name="Quản\u200btrị",
            )
        )
    assert run(w.users.get_by_email("moi-dinh-dang@x.co")) is None

    user = run(
        w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="doi-ten@x.co",
            password=PASSWORD,
            name="Tên Thật",
        )
    )
    with pytest.raises(ValidationError):
        run(
            w.auth.change_display_name(
                user_id=user.id, name="Tên\u202eThật"
            )
        )
    saved = run(w.users.get_by_id(user.id))
    assert saved.name == "Tên Thật"


def test_normal_vietnamese_japanese_emoji_name_kept():
    w = World()
    result = run(
        w.auth.register(
            email="ten-thuong@x.co",
            password=PASSWORD,
            name="Nguyễn かおる 🌸",
            consent=True,
        )
    )
    user = run(w.users.get_by_id(result.user_id))
    assert user.name == "Nguyễn かおる 🌸"
