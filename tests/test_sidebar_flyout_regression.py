"""Regression: flyout subtab sidebar (#studyFlyout) khong duoc quay lai.

Trinh tu loi (truoc PR #172, con tren main): sidebar thu gon o man to
(768/1440) -> di chuot qua tab Hoc -> #studyFlyout display:block bay ra
ben phai, trung 5 muc subtab von da hien truc tiep trong sidebar.
PR #172 bo flyout tren dev; test nay khoa lai:
- layout.js khong tao flyout nua, chi chan/go node sot tu cache cu;
- dieu huong du: sidebar (>=768px) 5 subtab Hoc truc tiep + Xep hang
  cap chinh; mobile popup #studySubMenu 5 muc Hoc, tabbar co Xep hang.
- hover/focus/touch: hover mo tam thoi nhom Hoc, focus ban phim mo nhom,
  cham tab Hoc mobile bat/tat popup.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
LAYOUT_JS = (FRONTEND / "assets" / "layout.js").read_text(encoding="utf-8")
SIDEBAR = (FRONTEND / "src" / "partials" / "sidebar.html").read_text(encoding="utf-8")
BOTTOMNAV = (FRONTEND / "src" / "partials" / "bottomnav.html").read_text(encoding="utf-8")

STUDY_ITEMS = [
    ("vocab", "/study", "Từ vựng"),
    ("grammar", "/grammar", "Ngữ pháp"),
    ("foundations", "/foundations", "Kiến thức nền"),
    ("kanji", "/kanji", "Kanji"),
    ("kana", "/kana", "Bảng chữ cái"),
]


def _anchor(html: str, nav: str) -> str:
    m = re.search(r'<a href="[^"]*"[^>]*data-nav="%s"[^>]*>.*?</a>' % nav, html, re.S)
    assert m, f"thieu link data-nav={nav}"
    return m.group(0)


def _icon_paths(anchor: str) -> list[str]:
    return re.findall(r'<path d="([^"]+)"', anchor)


def test_layout_js_does_not_create_study_flyout():
    # Khong tao node/handler flyout nua (ke ca ban hash phuc vu).
    for src in [LAYOUT_JS] + [
        p.read_text(encoding="utf-8")
        for p in (FRONTEND / "assets").glob("layout.*.js")
    ]:
        assert "data-flyout-nav" not in src
        assert "showFlyout" not in src
        assert not re.search(r"\.id\s*=\s*'studyFlyout'", src)
        assert "flyout.style.display = 'block'" not in src
    # Chi con chan CSS + go node sot tu JS cu trong cache.
    assert "'#studyFlyout { display: none !important; }'" in LAYOUT_JS
    assert "querySelectorAll('#studyFlyout')" in LAYOUT_JS


def test_sidebar_and_mobile_submenu_have_five_synced_items():
    submenu = re.search(r'id="studySubMenu".*?</div>', BOTTOMNAV, re.S).group(0)
    for nav, href, label in STUDY_ITEMS:
        side = _anchor(SIDEBAR, nav)
        menu = _anchor(submenu, nav)
        for anchor in (side, menu):
            assert f'href="{href}"' in anchor
            assert label in anchor
        # Icon dong bo sidebar <-> popup mobile.
        assert _icon_paths(menu) == _icon_paths(side), nav
        assert 'class="study-sub-item ' in menu
    assert 'data-nav="ranking"' not in submenu
    assert 'data-nav="ranking"' in BOTTOMNAV.split('id="studySubMenu"')[0]
    assert 'data-nav="ranking"' in SIDEBAR
    # Popup chi mobile; sidebar chi tu md tro len -> man to khong trung.
    assert BOTTOMNAV.startswith('<nav id="bottomNav" aria-label="Điều hướng chính trên điện thoại" class="md:hidden ')
    assert 'class="hidden md:flex ' in SIDEBAR


def test_generated_pages_ranking_top_level_not_in_submenu():
    for page in sorted(FRONTEND.glob("*.html")):
        html = page.read_text(encoding="utf-8")
        if 'id="studySubMenu"' not in html:
            continue
        submenu = re.search(r'id="studySubMenu".*?</div>', html, re.S).group(0)
        assert 'data-nav="ranking"' not in submenu, page.name
        assert 'data-nav="chatbot"' not in html, page.name
        assert 'data-nav="ranking"' in html, page.name


def test_hover_focus_touch_paths_present():
    # Hover chuot that: mo tam thoi nhom Hoc, roi chuot tra ve co dinh,
    # khong dong khi focus ban phim dang trong nhom.
    assert "studyGroupEl.addEventListener('mouseenter'" in LAYOUT_JS
    assert "studyGroupEl.contains(document.activeElement)" in LAYOUT_JS
    # Focus ban phim: focusin mo nhom, focusout ra ngoai thi dong lai.
    assert "studyGroupEl.addEventListener('focusin'" in LAYOUT_JS
    assert "studyGroupEl.addEventListener('focusout'" in LAYOUT_JS
    # Cham mobile: tap tab Hoc bat/tat popup (chuot that thi hover mo).
    assert "studyTabBtn.addEventListener('click'" in LAYOUT_JS
    # Bat/tat qua helper open/closeStudyPopup (giu aria-expanded + tra focus);
    # Enter/Space ban phim (detail=0) khong bi hover chuot that chan.
    assert "function openStudyPopup()" in LAYOUT_JS
    assert "function closeStudyPopup(returnFocus)" in LAYOUT_JS
    assert "if (hasRealMouse && e.detail > 0) return;" in LAYOUT_JS
