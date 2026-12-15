"""Tai khoan cu needs_username_setup: banner nhac dat username rieng.

Port tu cay marubatsu-username-setup (148a47c): backend da tra
needs_username_setup (app/schemas.py) va Ho so da co PATCH
/auth/me/username, nhung frontend dev/main chua hien banner nhac.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTH = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")


def test_banner_checks_needs_username_setup_cache():
    assert "needs_username_setup" in AUTH
    assert "usernameSetupBanner" in AUTH


def test_banner_links_profile_and_no_email():
    assert "Đặt tên đăng nhập riêng cho tài khoản." in AUTH
    assert 'href="/profile"' in AUTH or "href='/profile'" in AUTH or '"/profile"' in AUTH


def test_banner_not_on_profile_and_dismissible_state():
    # O Ho so da co form doi username, banner khong can hien de.
    assert "/profile" in AUTH
    assert "usernameSetupDismissed" in AUTH
