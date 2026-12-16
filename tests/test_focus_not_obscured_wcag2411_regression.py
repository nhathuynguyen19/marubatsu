"""WCAG 2.4.11 Focus Not Obscured (Minimum).

Bug: mobile cuon len lam tabbar hien lai, sau do Tab tu phan trang Tra
cuu toi link ghi cong KanjiVG/CC BY-SA o footer: hai link da nam trong
viewport nen trinh duyet khong cuon them, toan bo chieu cao link nam
duoi tabbar co dinh (focus khong thay). Tuong tu Shift+Tab nguoc len
phan tu sat mep tren co the nam duoi header sticky.
Sua: scroll-margin tren phan tu focus-visible trong main/footer de
trinh duyet cuon du khoang trong cho header/tabbar/bong bong chatbot;
khong ap trong dialog (cuon noi bo rieng).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "frontend/assets/app.css").read_text(encoding="utf-8")


def _block():
    start = CSS.index("/* FOCUS-NOT-OBSCURED-START */")
    end = CSS.index("/* FOCUS-NOT-OBSCURED-END */", start)
    return CSS[start:end]


def test_focus_visible_scroll_margin_clears_sticky_header():
    block = _block()
    assert "main :where(a[href], button, input, select, textarea, summary, [tabindex]):focus-visible" in block
    assert "footer :where(a[href], button, input, select, textarea, summary, [tabindex]):focus-visible" in block
    # Header sticky cao 64px o ca ba co; 80px de lai khoang trong.
    assert "scroll-margin-top: 80px" in block


def test_focus_visible_scroll_margin_clears_chat_bubble_desktop_tablet():
    block = _block()
    # Bong bong chatbot tablet/desktop: bottom 24 + cao 48 = 72px.
    assert "scroll-margin-bottom: 88px" in block


def test_mobile_scroll_margin_clears_tabbar_and_bubble():
    block = _block()
    assert "@media (max-width: 767px)" in block
    # Tabbar 66px, bong bong nam tren tabbar toi ~130px tu mep duoi.
    assert "scroll-margin-bottom: calc(144px + env(safe-area-inset-bottom))" in block


def test_dialog_internal_scroll_not_offset():
    block = _block()
    assert '[role="dialog"] :where(a[href], button, input, select, textarea, summary, [tabindex]):focus-visible' in block
    assert '[role="alertdialog"] :where(a[href], button, input, select, textarea, summary, [tabindex]):focus-visible' in block
    assert "scroll-margin-top: 0" in block
    assert "scroll-margin-bottom: 0" in block
