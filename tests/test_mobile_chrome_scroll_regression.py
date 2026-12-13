"""Regression: header B + tabbar mobile an/hien theo cuon.

Trinh tu: mobile cuon xuong qua 70/80px + tich luy >24px thi header
va tabbar truot an; cuon len >12px tabbar hien, >24px header hien;
dau/cuoi trang luon hien. Tablet/desktop khong doi.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYOUT = (ROOT / "frontend" / "assets" / "layout.js").read_text(encoding="utf-8")
HEADER = (ROOT / "frontend" / "src" / "partials" / "header.html").read_text(encoding="utf-8")
BOTTOMNAV = (ROOT / "frontend" / "src" / "partials" / "bottomnav.html").read_text(encoding="utf-8")


def test_chrome_ids_exist():
    assert 'id="appHeader"' in HEADER
    assert 'id="bottomNav"' in BOTTOMNAV


def test_mobile_only_transform_and_reduced_motion():
    assert "@media (max-width: 767px)" in LAYOUT
    assert "#appHeader.mb-chrome-hidden { transform: translateY(-100%); }" in LAYOUT
    assert "#bottomNav.mb-chrome-hidden { transform: translateY(100%); }" in LAYOUT
    assert "@media (prefers-reduced-motion: reduce)" in LAYOUT
    assert "#appHeader, #bottomNav { transition: none; }" in LAYOUT


def test_exact_scroll_thresholds_and_edges():
    assert "window.matchMedia('(max-width: 767px)')" in LAYOUT
    assert "if (y <= 8 || maxY - y <= 4)" in LAYOUT
    assert "if (downAcc > 24 && !focusInside)" in LAYOUT
    assert "if (y > 70) setHidden(header, true);" in LAYOUT
    assert "if (y > 80)" in LAYOUT
    assert "} else if (upAcc > 12) {" in LAYOUT
    assert "if (upAcc > 24) setHidden(header, false);" in LAYOUT
    assert "{ passive: true }" in LAYOUT
    assert "window.requestAnimationFrame(update)" in LAYOUT


def test_hidden_chrome_not_focusable_and_popup_closes():
    assert "el.setAttribute('aria-hidden', 'true');" in LAYOUT
    assert "if ('inert' in el) el.inert = true;" in LAYOUT
    assert "studySubMenu.classList.add('hidden');" in LAYOUT
    assert "studyTabBtn.setAttribute('aria-expanded', 'false');" in LAYOUT
