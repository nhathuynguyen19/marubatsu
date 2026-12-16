"""color-scheme theo theme: dieu khien goc trinh duyet (thanh cuon,
dropdown select, checkbox/radio/range goc, autofill) phai theo
theme sang/toi cua trang.

Ra 16/12/2026: theme toi qua class html.dark nhung khong khai bao
color-scheme o dau ca (CSS lan meta) — trinh duyet giu dieu khien
goc o che do sang tren nen toi #0F0F0F, thanh cuon trang choi va
dropdown/checkbox lech theme. Khai bao :root light + html.dark dark
trong ca tools/input.css lan frontend/assets/app.css.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
INPUT_CSS = (ROOT / "tools/input.css").read_text(encoding="utf-8")
APP_CSS = (ROOT / "frontend/assets/app.css").read_text(encoding="utf-8")


def _block(text):
    m = re.search(r"/\* COLOR-SCHEME-START \*/(.*?)/\* COLOR-SCHEME-END \*/",
                  text, re.S)
    assert m, "thieu khoi COLOR-SCHEME"
    return m.group(1)


def test_root_declares_light_color_scheme():
    for text in (INPUT_CSS, APP_CSS):
        block = _block(text)
        assert re.search(r":root\s*\{[^}]*color-scheme:\s*light\s*;",
                         block), block


def test_dark_theme_declares_dark_color_scheme():
    for text in (INPUT_CSS, APP_CSS):
        block = _block(text)
        assert re.search(r"html\.dark\s*\{[^}]*color-scheme:\s*dark\s*;",
                         block), block


def test_no_color_scheme_outside_block():
    # Mot nguon duy nhat trong khoi danh dau, tranh khai bao trung
    # mau thuan o noi khac lam lech theme.
    for text in (INPUT_CSS, APP_CSS):
        rest = re.sub(r"/\* COLOR-SCHEME-START \*/.*?/\* COLOR-SCHEME-END \*/",
                      "", text, flags=re.S)
        assert "color-scheme:" not in rest


def test_theme_bootstrap_still_uses_dark_class():
    # Khai bao CSS chi dung khi bootstrap theme van gan class dark
    # len <html> truoc lan ve dau tien o ca 3 layout.
    for name in ("layout.html", "layout-landing.html",
                 "layout-standalone.html"):
        src = (ROOT / "frontend/src" / name).read_text(encoding="utf-8")
        assert "classList.add('dark')" in src, name
