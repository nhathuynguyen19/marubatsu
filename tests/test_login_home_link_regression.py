"""Regression: the auth co nut "Ve trang chu" (Chu tich 14:42-14:47 13/12).

The dang nhap/dang ky/quen mat khau/dat lai mat khau/xac minh email
khong co link chu ve trang chu: sidebar chi hien >=768px, mobile chi
co logo icon khong chu o header. Khoa: moi the auth co link href="/"
chu "Ve trang chu" tren cung the (truoc tieu de), vung cham 44px
(h-11), khong pha form/captcha/link lien quan.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LINK = 'href="/" class="inline-flex items-center gap-2 h-11'

# (thu muc content, file generated, tieu de the, id form/chinh)
AUTH_PAGES = [
    ("login", "dang-nhap.html", "PAGE_TITLE: Đăng nhập", 'id="loginForm"'),
    ("register", "dang-ky.html", "PAGE_TITLE: Đăng ký", 'id="registerForm"'),
    ("forgot-password", "quen-mat-khau.html", "PAGE_TITLE: Quên mật khẩu", 'id="forgotForm"'),
    ("reset-password", "dat-lai-mat-khau.html", "PAGE_TITLE: Đặt lại mật khẩu", 'id="resetForm"'),
    ("verify-email", "xac-minh-email.html", "PAGE_TITLE: Xác minh email", 'id="verifyingBox"'),
]


def _src(page):
    return (ROOT / f"frontend/src/content/{page}/index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("page,generated,title,main_id", AUTH_PAGES)
def test_auth_card_has_home_link_on_top(page, generated, title, main_id):
    src = _src(page)
    assert LINK in src
    assert "Về trang chủ" in src
    # Tren cung the: truoc tieu de va truoc form/noi dung chinh.
    assert src.index("Về trang chủ") < src.index(title)
    assert src.index("Về trang chủ") < src.index(main_id)


@pytest.mark.parametrize("page,generated,title,main_id", AUTH_PAGES)
def test_generated_auth_page_has_home_link(page, generated, title, main_id):
    html = (ROOT / f"frontend/{generated}").read_text(encoding="utf-8")
    assert "Về trang chủ" in html
    # Link trong the (khac logo/sidebar): co chu + h-11.
    assert LINK in html


def test_login_form_and_links_unchanged():
    login = _src("login")
    assert 'id="loginForm"' in login
    assert 'id="altchaWidget"' in login
    assert 'href="/forgot-password"' in login
    assert 'href="/register"' in login
    assert 'id="submitBtn"' in login
