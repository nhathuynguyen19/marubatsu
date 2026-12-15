"""device_label dang nhap chuan hoa truoc khi ghi refresh_tokens.

Ten hien thi da chuan hoa o #840, nhung device_label ghi nguyen
van: toan khoang trang thanh nhan "trong ma khong NULL", khoang
trang ben trong nhieu lop/tab/xuong dong, ky tu dieu khien va
dang NFD lot nguyen van vao cot nhan thiet bi. Cung mot thiet bi
nhin thay luu nhieu dang khac nhau tuy client gui.
"""

from __future__ import annotations

import unicodedata

from app.models import RefreshToken
from tests.test_auth import PASSWORD, register_user
from tests.world import World, run


def _labels(w: World) -> list:
    rows = list(w.store.table(RefreshToken).values())
    return [row.device_label for row in rows]


def _login(w: World, email: str, label) -> None:
    run(w.auth.login(email=email, password=PASSWORD,
                     device_label=label))


def test_login_device_label_collapsed_and_nfc():
    w = World()
    register_user(w, "nhan@x.co")
    nfd = unicodedata.normalize("NFD", "Điện thoại")
    _login(w, "nhan@x.co", f"  {nfd.replace(' ', '   \t\n ')}  ")
    assert _labels(w) == ["Điện thoại"]
    assert unicodedata.is_normalized("NFC", _labels(w)[0])


def test_login_device_label_blank_none_and_web_kept():
    w = World()
    register_user(w, "trang@x.co")
    _login(w, "trang@x.co", " \t\n ")
    _login(w, "trang@x.co", "web")
    _login(w, "trang@x.co", None)
    assert _labels(w) == [None, "web", None]


def test_login_device_label_control_chars_removed_not_rejected():
    w = World()
    register_user(w, "dieu-khien@x.co")
    # Nhan rac khong duoc lam hong dang nhap: bo ky tu dieu khien,
    # giu phan nhin thay, khong chen khoang trang thay the.
    _login(w, "dieu-khien@x.co", "iPh\x01one\x7f 15")
    assert _labels(w) == ["iPhone 15"]


def test_login_device_label_nfc_expansion_capped_100():
    w = World()
    register_user(w, "dai@x.co")
    # U+0344 NFC tach thanh 2 ky tu: 100 ky tu nguyen van (dung
    # tran schema) thanh 200 sau NFC, vuot cot String(100) neu
    # ghi thang. Cat ve 100 sau chuan hoa, dang nhap van qua.
    _login(w, "dai@x.co", "̈́" * 100)
    expected = unicodedata.normalize("NFC", "̈́" * 100)[:100]
    assert _labels(w)[0] == expected
    assert len(_labels(w)[0]) == 100
