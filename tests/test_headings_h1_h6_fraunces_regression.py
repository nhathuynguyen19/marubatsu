"""Regression: moi the h1-h6 dung chung Fraunces 600 toan site.

Chu tich chot 13/12/2026: tat ca the h1-h6 nen dung cung mot font.
Quy tac nam o CSS nen dung chung (tools/input.css + frontend/assets/app.css)
de ap cho heading hien tai, heading JS sinh sau va h4-h6 tuong lai.
Glyph tieng Nhat fallback Shippori Mincho/Noto Serif JP.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
RULE = """h1,
h2,
h3,
h4,
h5,
h6 {
  font-family: 'Fraunces', 'Shippori Mincho B1', 'Noto Serif JP', serif !important;
  font-weight: 600 !important;
}"""


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_global_heading_rule_in_input_and_built_css():
    assert RULE in read("tools/input.css")
    assert RULE in read("frontend/assets/app.css")


def test_layouts_load_shared_fonts_and_app_css():
    for name in ("layout.html", "layout-standalone.html"):
        text = read(f"frontend/src/{name}")
        assert "assets/fonts.css" in text, name
        assert "assets/app.css" in text, name
        assert text.index("assets/fonts.css") < text.index("assets/app.css"), name


def test_source_headings_covered_without_inline_font_family():
    headings = []
    for path in SRC.rglob("*.html"):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"<h([1-6])\b([^>]*)>", text, re.I):
            headings.append((path.relative_to(ROOT), match.group(1), match.group(2)))
    assert headings
    assert {level for _, level, _ in headings} >= {"1", "2", "3"}
    # Inline font-family tren the heading se thang CSS dung chung; cam de
    # tranh mot trang lech font. Utility font-jp/font-sans van bi quy tac
    # !important o tren thang, nen khong can sua tung the.
    offenders = [
        (str(path), level, attrs)
        for path, level, attrs in headings
        if re.search(r"style\s*=\s*['\"][^'\"]*font-family\s*:", attrs, re.I)
    ]
    assert offenders == []


def test_body_sans_and_japanese_fallback_unchanged():
    config = read("tools/tailwind.config.js")
    assert 'sans: [\'"Be Vietnam Pro"\', \'"Noto Sans JP"\', \'sans-serif\']' in config
    assert "fraunces: ['Fraunces', 'serif']" in config
    assert "Shippori Mincho B1" in config
    fonts = read("frontend/assets/fonts.css")
    assert "font-family: 'Fraunces'" in fonts
    assert "font-weight: 600" in fonts
    assert "U+1EA0-1EF9" in fonts  # dau tieng Viet
