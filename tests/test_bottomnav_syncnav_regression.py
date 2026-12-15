"""Regression: highlight bottomnav mobile ket o tab tai dau tien.

Trinh tu loi: mo Hoc -> Tra cuu -> Ghi chep -> Bang chu cai -> Hoc
(va mo Tra cuu -> Hoc). Shell #content giu layout/bottomnav dung yen,
syncNav cu chi doi aria-current cho Tra cuu/Ghi chep/Bang chu cai,
khong go/gan BNAV_IDLE/BNAV_ACTIVE da nuong luc build; rieng nut Hoc
bottomnav con bi doi nham bo lop sidebar. Ket qua highlight visual ket
o tab dau hoac sai bo lop du aria-current dung.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
TAB_SHELL = (FRONTEND / "assets" / "tab-shell.js").read_text(encoding="utf-8")
BOTTOMNAV = (FRONTEND / "src" / "partials" / "bottomnav.html").read_text(
    encoding="utf-8"
)
BUILD_PAGES = (ROOT / "tools" / "build-pages.py").read_text(encoding="utf-8")


def test_bottomnav_main_items_have_marker_class():
    main = BOTTOMNAV.split('id="studySubMenu"', 1)[0]
    assert re.findall(
        r'<(?:a|button)[^>]*data-nav="([^"]+)"[^>]*class="bottom-nav-item ',
        main,
    ) == ["study-parent", "lookup", "add-words", "ranking"]
    # Popup Hoc khong mang marker: muc con chi dong bo aria-current + CSS rieng.
    submenu = BOTTOMNAV.split('id="studySubMenu"', 1)[1]
    assert "bottom-nav-item" not in submenu


def test_syncnav_swaps_bottomnav_classes_and_label_weight():
    # Bo lop khop phan khac nhau giua BNAV_IDLE/BNAV_ACTIVE luc build.
    assert "BNAV_IDLE = ('flex flex-col items-center gap-0.5 py-1.5 rounded-xl '" in BUILD_PAGES
    assert "'text-gray-500 dark:text-gray-400')" in BUILD_PAGES
    assert "'bg-[#E3E9F2] dark:bg-[#2F4B7C] text-[#2F4B7C] '" in BUILD_PAGES
    assert "var BNAV_IDLE = ['text-gray-500', 'dark:text-gray-400'];" in TAB_SHELL
    assert "var BNAV_ACTIVE = ['bg-[#E3E9F2]', 'dark:bg-[#2F4B7C]'," in TAB_SHELL
    assert "'text-[#2F4B7C]', 'dark:text-white', 'font-semibold'];" in TAB_SHELL

    # Bottomnav duoc xu ly truoc sidebar: nut Hoc mobile khong bi gan
    # NAV_PARENT cua sidebar, cac tab con lai khong chi doi aria-current.
    bottom_branch = TAB_SHELL.index("el.classList.contains('bottom-nav-item')")
    sidebar_branch = TAB_SHELL.index("el.classList.contains('side-nav-item')")
    assert bottom_branch < sidebar_branch
    assert "swapClasses(el, BNAV_IDLE.concat(BNAV_ACTIVE)," in TAB_SHELL
    assert "active ? BNAV_ACTIVE : BNAV_IDLE" in TAB_SHELL
    assert "label.classList.toggle('font-medium', !active)" in TAB_SHELL
    # Trang tai dau tien cung dong bo (nut Hoc la <button>, build khong
    # gan aria-current cho button).
    assert "\n  syncNav(current);\n  setTitle(current);" in TAB_SHELL


def test_generated_pages_and_hashed_shell_carry_fix():
    hashed = sorted((FRONTEND / "assets").glob("tab-shell.*.js"))
    assert hashed, "thieu ban hash tab-shell"
    for path in hashed:
        src = path.read_text(encoding="utf-8")
        assert "bottom-nav-item" in src, path.name
        assert "BNAV_ACTIVE" in src, path.name
    for page in sorted(FRONTEND.glob("*.html")):
        html = page.read_text(encoding="utf-8")
        if 'id="studySubMenu"' not in html:
            continue
        main = html.split('id="studySubMenu"', 1)[0]
        assert main.count("bottom-nav-item") == 4, page.name
