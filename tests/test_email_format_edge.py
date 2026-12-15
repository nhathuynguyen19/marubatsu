"""Email chua khoang trang noi bo/Cf/nhieu @ van dang ky duoc.

_validate_email chi kiem co @ (partition lay @ dau) va domain chua
dau cham: email chua khoang trang noi bo, ky tu dieu khien, ky tu
dinh dang vo hinh/bidi (category Cf), nhieu @, hoac nhan domain
rong van qua dang ky/Admin tao. Tai khoan nhu vay khong gui duoc
thu xac minh/dat lai, va bien the Cf nhin giong het email that
nhung khac chuoi nen ne unique users.email, tach tai khoan trung
vo hinh. Email Unicode co dau/fullwidth da chot o #821 giu nguyen.
"""
from __future__ import annotations

import pytest

from app.services.errors import ValidationError
from tests.world import run, seed_basic

PASSWORD = "Passw0rd!"


def _register(w, email, username):
    return run(
        w.auth.register(
            email=email,
            password=PASSWORD,
            username=username,
            consent=True,
        )
    )


@pytest.mark.parametrize(
    "email",
    [
        "huy nguyen@example.com",  # khoang trang noi bo
        "huy\tnguyen@example.com",  # tab noi bo
        "huy\u200bnguyen@example.com",  # zero-width
        "huy@example.com\ufeff",  # BOM cuoi (strip khong bo)
        "huy\u202enguyen@example.com",  # bidi override
        "huy\u2066nguyen@example.com",  # bidi isolate
        "huy\x01nguyen@example.com",  # dieu khien
        "huy@@example.com",  # nhieu @
        "huy@nguyen@example.com",  # @ thu hai o domain
        "huy@.example.com",  # nhan domain dau rong
        "huy@example.com.",  # nhan domain cuoi rong
        "huy@example..com",  # nhan domain giua rong
    ],
)
def test_register_rejects_malformed_email(email):
    w = seed_basic()
    with pytest.raises(ValidationError):
        _register(w, email, "huy.edge")


def test_register_cf_variant_does_not_create_invisible_duplicate():
    w = seed_basic()
    _register(w, "huy@example.com", "huy.that")
    with pytest.raises(ValidationError):
        _register(w, "huy\u200b@example.com", "huy.vo.hinh")


def test_admin_create_rejects_malformed_email():
    w = seed_basic()
    res = _register(w, "admin@example.com", "admin.edge")
    admin = run(w.users.get_by_id(res.user_id))
    admin.role = "admin"
    with pytest.raises(ValidationError):
        run(
            w.auth.create_user_by_admin(
                admin_id=admin.id,
                email="moi nguoi@example.com",
                password=PASSWORD,
            )
        )


def test_unicode_and_fullwidth_email_still_register():
    w = seed_basic()
    res = _register(w, "  Chào@Example.COM ", "chao.edge")
    user = run(w.users.get_by_id(res.user_id))
    assert user.email == "chào@example.com"
    other = _register(w, "ｈｕｙ@example.com", "huy.fullwidth.edge")
    assert other.user_id != res.user_id
