"""Regression: muc sidebar cap tren active VAN HIEN o tablet.

Trinh tu goc: Chu tich bao 23:39 13/12/2026 muc sidebar dang
hien/to o man vua; PR #526 an moi muc cap tren aria-current=page
o 768-1023 nhung Chu tich da HUY #526 do hieu sai pham vi.
Pham vi dung: Chatbot khong nam o sidebar/tabbar (bong bong GIF
mobile + tablet/desktop, chuan 15/12); Xep hang cap chinh; muc cap tren dang active
(vd Tra cuu o /lookup 768x1024) phai hien binh thuong o tablet
cung nhu desktop. Test nay khoa khong cho rule an #526 quay lai
va khoa Chatbot khong quay lai sidebar.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYOUT_JS = (ROOT / "frontend" / "assets" / "layout.js").read_text(encoding="utf-8")
SIDEBAR = (ROOT / "frontend" / "src" / "partials" / "sidebar.html").read_text(encoding="utf-8")
BOTTOMNAV = (ROOT / "frontend" / "src" / "partials" / "bottomnav.html").read_text(encoding="utf-8")
LOOKUP = (ROOT / "frontend" / "tra-cuu.html").read_text(encoding="utf-8")


def _tablet_block():
    start = LAYOUT_JS.index("@media (min-width: 768px) and (max-width: 1023px)")
    end = LAYOUT_JS.index("/* Thu gon sidebar", start)
    return LAYOUT_JS[start:end]


def test_tablet_does_not_hide_top_level_active_sidebar_item():
    block = _tablet_block()
    # Rule da huy cua #526 khong duoc quay lai o bat ky dau trong layout.js.
    assert '#sidebar > nav > a.side-nav-item[aria-current="page"]' not in LAYOUT_JS
    assert 'a.side-nav-item[aria-current="page"]' not in block
    # Khong an toan bo nav/sidebar o tablet.
    assert "#sidebar > nav { display: none" not in block
    assert "#sidebar { display: none" not in block


def test_chatbot_not_in_sidebar_or_tabbar_ranking_is_top_level():
    assert 'data-nav="chatbot"' not in SIDEBAR
    assert 'data-nav="chatbot"' not in BOTTOMNAV
    assert 'data-nav="ranking"' in BOTTOMNAV
    assert 'data-nav="ranking"' in SIDEBAR
    # Muc cap tren Tra cuu van co trong sidebar de active o /lookup.
    assert 'data-nav="lookup"' in SIDEBAR
    assert 'data-nav="lookup"' in LOOKUP
