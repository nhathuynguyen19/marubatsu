"""Stylesheet in an (@media print) toan frontend.

Ra 16/12/2026: khong co khoi @media print/@page nao trong
tools/input.css lan frontend/assets/app.css. Probe Playwright
emulate_media(media="print") trang Ngu phap: ban in y het man hinh
— sidebar sticky, header sticky, tabbar mobile fixed, bong bong
chatbot fixed, skip link fixed deu hien tren giay; theme toi in
nen #0F0F0F chu gan trang (may in bo nen thi chu trang tren giay
trang, in nen thi ton muc); main pb-24 mobile thua 96px cuoi ban in.

Khoi PRINT dung chung ca hai file CSS: an chrome dieu huong/co dinh,
ep nen trang chu den bat ke theme, main rong het trang in bo padding
duoi, tranh cat the/heading giua trang, @page le 12mm. Footer giu
lai (ghi cong KanjiVG/CC BY-SA o Tra cuu/Bang chu cai) nhung gon.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
INPUT_CSS = (ROOT / "tools/input.css").read_text(encoding="utf-8")
APP_CSS = (ROOT / "frontend/assets/app.css").read_text(encoding="utf-8")


def _block(text):
    m = re.search(r"/\* PRINT-START \*/(.*?)/\* PRINT-END \*/", text, re.S)
    assert m, "thieu khoi PRINT"
    return m.group(1)


def test_print_block_exists_in_both_css():
    for text in (INPUT_CSS, APP_CSS):
        block = _block(text)
        assert "@media print" in block
        assert "@page" in block


def test_print_hides_fixed_chrome():
    for text in (INPUT_CSS, APP_CSS):
        block = _block(text)
        for sel in ("#sidebar", "#appHeader", "#bottomNav",
                    "#mbChatBubble", "#mbChatPanel", ".mb-skip-link",
                    "#marubatsuToast"):
            assert sel in block, sel
        assert re.search(r"display:\s*none\s*!important", block)


def test_print_forces_light_paper_colors():
    for text in (INPUT_CSS, APP_CSS):
        block = _block(text)
        # Nen trang + chu den bat ke theme toi, khong in nen #0F0F0F.
        assert re.search(r"background:\s*#fff\s*!important", block)
        assert re.search(r"color:\s*#000\s*!important", block)
        assert "box-shadow: none !important" in block


def test_print_main_uses_full_page():
    for text in (INPUT_CSS, APP_CSS):
        block = _block(text)
        assert re.search(r"main\s*\{[^}]*max-width:\s*none\s*!important",
                         block, re.S)
        assert re.search(r"main\s*\{[^}]*padding-bottom:\s*0\s*!important",
                         block, re.S)


def test_print_avoids_awkward_page_breaks():
    for text in (INPUT_CSS, APP_CSS):
        block = _block(text)
        assert "break-inside: avoid" in block
        assert "break-after: avoid" in block


def test_no_print_rules_outside_block():
    # Mot nguon duy nhat trong khoi danh dau, tranh luat in trung
    # mau thuan o noi khac.
    for text in (INPUT_CSS, APP_CSS):
        rest = re.sub(r"/\* PRINT-START \*/.*?/\* PRINT-END \*/", "",
                      text, flags=re.S)
        assert "@media print" not in rest
        assert "@page" not in rest
