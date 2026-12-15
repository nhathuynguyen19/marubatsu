"""Menu tai khoan + popup Hoc mobile dung duoc bang ban phim (menu semantics)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOTTOMNAV = (ROOT / "frontend/src/partials/bottomnav.html").read_text(encoding="utf-8")
LAYOUT = (ROOT / "frontend/assets/layout.js").read_text(encoding="utf-8")
AUTH = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend/index.html").read_text(encoding="utf-8")


def test_study_popup_menu_semantics_and_touch_targets():
    for html in [BOTTOMNAV, GENERATED]:
        assert 'id="studyTabBtn" aria-haspopup="menu" aria-expanded="false" aria-controls="studySubMenu"' in html
        assert 'id="studySubMenu"' in html and 'role="menu"' in html
        assert html.count('role="menuitem"') >= 5
        assert "study-sub-item flex items-center gap-2.5 px-3 py-2.5" in html
        assert 'style="min-height:44px"' in html


def test_study_popup_keyboard_navigation():
    assert "function closeStudyPopup(returnFocus)" in LAYOUT
    assert "function studyPopupItems()" in LAYOUT
    assert "function focusStudyPopupItem(index)" in LAYOUT
    for key in ["'ArrowDown'", "'ArrowUp'", "'Home'", "'End'", "'Escape'", "'Tab'"]:
        assert key in LAYOUT
    # Ban phim Enter/Space sinh click detail=0: khong bi chan boi hover chuot that.
    assert "if (hasRealMouse && e.detail > 0) return;" in LAYOUT
    assert "studyTabBtn.focus();" in LAYOUT
    assert "studySubMenu.addEventListener('focusout'" in LAYOUT


def test_avatar_menu_semantics_and_touch_targets():
    assert 'id="avatarBtn" aria-haspopup="menu" aria-expanded="false" aria-controls="avatarMenu"' in AUTH
    assert 'id="avatarMenu" role="menu" aria-label="Menu tài khoản"' in AUTH
    assert AUTH.count('role="menuitem"') >= 4
    assert AUTH.count("min-height:44px") >= 4


def test_avatar_menu_keyboard_navigation():
    assert "function avatarMenuItems()" in AUTH
    assert "function focusAvatarMenuItem(index)" in AUTH
    assert "function closeMenu(returnFocus)" in AUTH
    for key in ["'ArrowDown'", "'ArrowUp'", "'Home'", "'End'", "'Escape'", "'Tab'"]:
        assert key in AUTH
    assert "menu.addEventListener('keydown'" in AUTH
    assert "btn.addEventListener('keydown'" in AUTH
    assert "menu.addEventListener('focusout'" in AUTH
    assert "closeMenu(true);" in AUTH
