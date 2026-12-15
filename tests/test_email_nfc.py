"""Email phai chuan hoa NFC nhu cac khoa tra cuu/ghi khac.

_normalize_email chi strip + lower, cot users.email unique va
get_by_email so khop nguyen van: dang ky email co dau dang NFD
(cha + dau huyen ket hop) roi dang nhap bang dang NFC khong khop
tai khoan, dang ky ca hai dang tao hai tai khoan trung email nhin
thay. Khoa thu dang nhap sai cung tach hai khoa NFD/NFC.
"""
from __future__ import annotations

import unicodedata
from datetime import datetime, timezone

import pytest

from app.services.errors import EmailTakenError
from tests.world import run, seed_basic

PASSWORD = "MatKhau123!"
NFC_EMAIL = "chào@example.com"
NFD_EMAIL = unicodedata.normalize("NFD", NFC_EMAIL)


def _register(w, email, username):
    return run(
        w.auth.register(
            email=email,
            password=PASSWORD,
            username=username,
            consent=True,
        )
    )


def test_register_nfd_email_stored_nfc_and_login_nfc():
    assert NFD_EMAIL != NFC_EMAIL
    w = seed_basic()
    res = _register(w, f"  {NFD_EMAIL.upper()}  ", "chao.nfc")
    user = run(w.users.get_by_id(res.user_id))
    assert user.email == NFC_EMAIL
    user.email_verified_at = datetime.now(timezone.utc)
    # Dang nhap dang NFC (va thua khoang trang/hoa thuong) khop dung
    # tai khoan da dang ky bang dang NFD.
    login = run(
        w.auth.login(email=f" {NFC_EMAIL.upper()} ", password=PASSWORD)
    )
    assert login.user_id == res.user_id
    login = run(w.auth.login(email=NFD_EMAIL, password=PASSWORD))
    assert login.user_id == res.user_id


def test_register_nfc_after_nfd_is_duplicate():
    w = seed_basic()
    _register(w, NFD_EMAIL, "chao.mot")
    with pytest.raises(EmailTakenError):
        _register(w, NFC_EMAIL, "chao.hai")


def test_ascii_email_unchanged_and_fullwidth_not_equivalent():
    w = seed_basic()
    res = _register(w, "  Huy.Nguyen@Example.COM ", "huy.nguyen")
    user = run(w.users.get_by_id(res.user_id))
    assert user.email == "huy.nguyen@example.com"
    # Fullwidth khong chuan hoa thanh ASCII: van la email khac,
    # khong bi gop nham vao tai khoan ASCII.
    other = _register(w, "ｈｕｙ@example.com", "huy.fullwidth")
    assert other.user_id != res.user_id
