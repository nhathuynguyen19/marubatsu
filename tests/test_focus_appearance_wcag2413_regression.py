"""Focus Appearance WCAG 2.4.13: chi bao focus it nhat chu vi 2px,
tuong phan thay doi >= 3:1.

Ra 16/12/2026 (probe Tab that 390px Tra cuu/Dang nhap/Hoc): da so
link/nut chi outline mac dinh Chromium 1px auto rgb(16,16,16) —
dien tich 1px < chu vi 2px, tren nen toi gan trung nen; o nhap
outline trong suot + vien 1px doi mau. Skip link 3px ho phach,
bong bong chatbot + nut phan trang 2px thuong hieu dung san.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
INPUT_CSS = (ROOT / "tools/input.css").read_text(encoding="utf-8")
APP_CSS = (ROOT / "frontend/assets/app.css").read_text(encoding="utf-8")


def _block(text):
    m = re.search(r"/\* FOCUS-APPEARANCE-START \*/(.*?)/\* FOCUS-APPEARANCE-END \*/",
                  text, re.S)
    assert m, "thieu khoi FOCUS-APPEARANCE"
    return m.group(1)


def test_global_focus_visible_outline_2px_brand():
    for text in (INPUT_CSS, APP_CSS):
        block = _block(text)
        # Outline 2px dac mau thuong hieu, thang outline-none cua
        # utility o nhap (specificity cao hon) bang !important.
        assert re.search(r":focus-visible[^{]*\{[^}]*outline:\s*2px solid #2F4B7C !important",
                         block), block
        assert "outline-offset: 2px" in block


def test_dark_focus_visible_lighter_for_contrast():
    for text in (INPUT_CSS, APP_CSS):
        block = _block(text)
        # Nen toi #0F0F0F: mau sang #7FA3D8 tuong phan > 3:1,
        # mau thuong hieu dam #2F4B7C chi ~2:1 tren nen toi.
        assert re.search(r"\.dark :focus-visible[^{]*\{[^}]*outline-color:\s*#7FA3D8 !important",
                         block), block


def test_main_content_programmatic_focus_no_giant_outline():
    for text in (INPUT_CSS, APP_CSS):
        block = _block(text)
        # Skip link Enter dua focus vao main#mainContent (tabindex=-1):
        # khong ve outline quanh toan bo noi dung.
        assert re.search(r"#mainContent:focus-visible\s*\{[^}]*outline:\s*none !important",
                         block), block


def test_skip_link_keeps_3px_amber():
    for text in (INPUT_CSS, APP_CSS):
        assert ".mb-skip-link:focus-visible" in text
        assert "outline: 3px solid #F59E0B" in text
