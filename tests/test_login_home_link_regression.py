"""Regression: trang /login co nut "Ve trang chu" (Chu tich 14:42 13/12).

The dang nhap khong co link chu ve trang chu: sidebar chi hien
>=768px, mobile chi co logo icon khong chu o header. Khoa: link
href="/" chu "Ve trang chu" tren cung the dang nhap, vung cham
44px (h-11), khong pha form/captcha/link Dang ky/Quen mat khau.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGIN = (ROOT / "frontend/src/content/login/index.html").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend/dang-nhap.html").read_text(encoding="utf-8")


def test_login_card_has_home_link_on_top():
    assert 'href="/" class="inline-flex items-center gap-2 h-11' in LOGIN
    assert "Về trang chủ" in LOGIN
    # Tren cung the: truoc tieu de Dang nhap va truoc form.
    assert LOGIN.index("Về trang chủ") < LOGIN.index("PAGE_TITLE: Đăng nhập")
    assert LOGIN.index("Về trang chủ") < LOGIN.index('id="loginForm"')


def test_login_form_and_links_unchanged():
    assert 'id="loginForm"' in LOGIN
    assert 'id="altchaWidget"' in LOGIN
    assert 'href="/forgot-password"' in LOGIN
    assert 'href="/register"' in LOGIN
    assert 'id="submitBtn"' in LOGIN


def test_generated_login_page_has_home_link():
    assert "Về trang chủ" in GENERATED
    # Link trong the (khac logo/sidebar): co chu + h-11.
    assert 'href="/" class="inline-flex items-center gap-2 h-11' in GENERATED
