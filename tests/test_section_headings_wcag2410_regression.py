"""WCAG 2.4.10 Section Headings: heading muc to chuc noi dung.

Loi that (ra 16/12/2026): 4 dialog co tieu de aria-labelledby nhung
khong phai heading (p/span) nen dieu huong theo heading cua trinh doc
man hinh khong toi duoc: modal chi tiet tu Tra cuu, modal hoc mini,
modal Kanji dung chung, modal chi tiet chu Bang chu cai. Ba vung noi
dung chinh khong co heading muc: danh sach ket qua Tra cuu, danh sach
Kanji, luoi the Kien thuc nen (the la button, khong dat heading trong
button duoc). Hop Gop y giu p theo chot heading-order (dung truoc h1).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FE = ROOT / "frontend"
SRC = FE / "src"


def _read(*parts):
    return Path(SRC, *parts).read_text(encoding="utf-8")


def test_lookup_dialog_titles_are_headings():
    lookup = _read("content", "lookup", "index.html")
    assert '<h2 id="wordModalWord"' in lookup
    assert '<p id="wordModalWord"' not in lookup
    # Chu mac dinh de khong heading rong truoc khi JS ghi de khi mo.
    assert re.search(r'<h2 id="wordModalWord"[^>]*>[^<]+</h2>', lookup)
    assert '<h2 id="miniTitle" class="mini-title">Học tại chỗ</h2>' in lookup
    assert '<span id="miniTitle"' not in lookup


def test_kanji_and_kana_dialog_titles_are_headings():
    kanji = _read("partials", "kanji-modal.html")
    assert '<h2 id="kanjiModalChar"' in kanji
    assert '<p id="kanjiModalChar"' not in kanji
    assert re.search(r'<h2 id="kanjiModalChar"[^>]*>[^<]+</h2>', kanji)
    kana = _read("content", "kana", "index.html")
    assert '<h2 id="modalRomaji"' in kana
    assert '<p id="modalRomaji"' not in kana


def test_content_regions_have_section_headings():
    lookup = _read("content", "lookup", "index.html")
    assert re.search(r'<h2[^>]*>Kết quả tra cứu</h2>', lookup)
    kanji = _read("content", "kanji", "index.html")
    assert re.search(r'<h2[^>]*>Danh sách kanji</h2>', kanji)
    foundations = _read("content", "foundations", "index.html")
    assert re.search(r'<h2[^>]*>Danh sách kiến thức nền</h2>', foundations)
    # Heading muc dung truoc luoi/danh sach tuong ung.
    assert lookup.index("Kết quả tra cứu") < lookup.index('id="wordList"')
    assert kanji.index("Danh sách kanji") < kanji.index('id="kanjiList"')
    assert foundations.index("Danh sách kiến thức nền") < foundations.index(
        'id="foundationsGrid"')


def test_section_headings_visually_hidden_not_display_none():
    # sr-only khong co trong app.css; dung inline visually-hidden,
    # khong display:none (trinh doc man hinh bo qua display:none).
    for parts, text in [
        (("content", "lookup", "index.html"), "Kết quả tra cứu"),
        (("content", "kanji", "index.html"), "Danh sách kanji"),
        (("content", "foundations", "index.html"), "Danh sách kiến thức nền"),
    ]:
        html = _read(*parts)
        m = re.search(r'<h2[^>]*style="([^"]*)"[^>]*>' + text + r'</h2>', html)
        assert m, text
        style = m.group(1)
        assert "clip-path:inset(50%)" in style, text
        assert "display:none" not in style.replace(" ", ""), text


def test_generated_pages_carry_section_headings():
    lookup = (FE / "tra-cuu.html").read_text(encoding="utf-8")
    assert '<h2 id="wordModalWord"' in lookup
    assert '<h2 id="miniTitle"' in lookup
    assert "Kết quả tra cứu</h2>" in lookup
    kanji = (FE / "kanji.html").read_text(encoding="utf-8")
    assert '<h2 id="kanjiModalChar"' in kanji
    assert "Danh sách kanji</h2>" in kanji
    kana = (FE / "bang-chu-cai.html").read_text(encoding="utf-8")
    assert '<h2 id="modalRomaji"' in kana
    foundations = (FE / "kien-thuc-nen.html").read_text(encoding="utf-8")
    assert "Danh sách kiến thức nền</h2>" in foundations
