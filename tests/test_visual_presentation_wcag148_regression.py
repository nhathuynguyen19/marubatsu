"""Visual Presentation WCAG 1.4.8 khoi van ban dai.

Khoi van ban phai co co che de: be rong dong <= 80 ky tu, khong can
deu hai ben, gian dong >= 1.5, khoang cach doan >= 1.5 lan gian
dong. Ra 16/12/2026 (probe 1440x900): Chinh sach/Dieu khoan doan
rong 1010px chu 14px ~144 ky tu/dong, line-height 1.43, khoang
cach doan 8/12px; Gioi thieu FAQ ~102 ky tu/dong, hero-note/
cando-note mot dong ~157-163 ky tu, block-head ~88 ky tu. Sua:
class long-form cho Chinh sach/Dieu khoan (56ch, 1.65, doan sau
2.475em) + gioi han 56ch cac doan dai Gioi thieu.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def test_legal_pages_use_long_form():
    for page in ("privacy-policy", "terms-of-use"):
        src = _read(f"frontend/src/content/{page}/index.html")
        assert 'class="long-form ' in src or " long-form " in src, page


def test_long_form_css_in_input_and_app():
    for css in ("tools/input.css", "frontend/assets/app.css"):
        text = _read(css)
        m = re.search(r"\.long-form p,\s*\.long-form li \{([^}]*)\}", text)
        assert m, css
        assert "max-width: 56ch" in m.group(1), css
        assert "line-height: 1.65" in m.group(1), css
        m2 = re.search(r"\.long-form p \+ p,\s*\.long-form ul \+ p \{([^}]*)\}", text)
        assert m2, css
        assert "margin-top: 2.475em" in m2.group(1), css


def test_gioi_thieu_long_paragraphs_capped_56ch():
    src = _read("frontend/src/content/gioi-thieu/index.html")
    assert re.search(r"details\.qa p\{[^}]*max-width:56ch", src)
    assert re.search(r"\.hero-note\{[^}]*max-width:56ch[^}]*margin-inline:auto", src)
    assert re.search(r"\.cando-note\{[^}]*max-width:56ch[^}]*margin-inline:auto", src)
    assert re.search(r"\.block-head p\{[^}]*max-width:56ch", src)


def test_no_justified_text_anywhere():
    for path in (ROOT / "frontend/src").rglob("*.html"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        assert "text-justify" not in text, path
        assert not re.search(r"text-align:\s*justify", text), path
    for css in ("tools/input.css", "frontend/assets/app.css"):
        assert not re.search(r"text-align:\s*justify", _read(css)), css


def test_generated_legal_pages_carry_long_form():
    for page in ("chinh-sach-bao-mat.html", "dieu-khoan-su-dung.html"):
        assert "long-form" in _read(f"frontend/{page}"), page
