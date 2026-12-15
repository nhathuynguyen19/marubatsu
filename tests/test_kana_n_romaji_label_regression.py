"""Regression nhãn romaji ん/ン trên bảng chữ cái.

Lỗi thật còn trên dev/main 14/12/2026 (cây kana-n, PR #180 chưa merge):
ô ん (Hiragana) và ン (Katakana) ghi data-romaji="a" + nhãn dưới ô "a"
(nguyên âm cột a) thay vì "n". Modal đã tra KANA_ROMAJI nên hiện đúng
"n", nhưng nhãn nhìn thấy trên bảng và nhãn ngữ cảnh feedback
(feedback-context dùng cell.dataset.romaji) đều sai thành "a".
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "frontend" / "src" / "content" / "kana" / "index.html"
GENERATED = [
    REPO / "frontend" / "bang-chu-cai.html",
    REPO / "frontend" / "kana.html",
    REPO / "frontend" / "content-only" / "kana.html",
]

CELL = re.compile(
    r'data-kana="(?P<kana>[^"]+)" data-romaji="(?P<romaji>[^"]+)" '
    r'data-script="(?P<script>[^"]+)"[^>]*>'
    r'<span class="block font-jp[^"]*"[^>]*>(?P<glyph>[^<]+)</span>'
    r'<span class="block text-\[11px\] text-gray-500 dark:text-gray-400">(?P<label>[^<]+)</span>'
)


def cells(path):
    return {
        m.group("kana"): m.groupdict()
        for m in CELL.finditer(path.read_text(encoding="utf-8"))
    }


def test_n_cells_label_and_data_romaji_are_n():
    found = cells(SRC)
    for kana, script in (("ん", "Hiragana"), ("ン", "Katakana")):
        cell = found[kana]
        assert cell["script"] == script
        assert cell["romaji"] == "n", f"{kana} data-romaji={cell['romaji']!r}"
        assert cell["label"] == "n", f"{kana} nhãn dưới ô={cell['label']!r}"


def test_vowel_cells_unchanged():
    found = cells(SRC)
    # Nguyên âm cột vẫn đúng, không sửa lan: あ/ア là "a", か cột a vẫn "a".
    for kana in ("あ", "ア", "か", "カ"):
        assert found[kana]["romaji"] == "a"
        assert found[kana]["label"] == "a"
    assert len(found) == 92


def test_modal_romaji_map_still_n():
    html = SRC.read_text(encoding="utf-8")
    assert "'を':'wo','ん':'n'" in html
    assert "'ヲ':'wo','ン':'n'" in html


def test_generated_pages_carry_n_label():
    for path in GENERATED:
        if not path.exists():
            continue
        found = cells(path)
        assert found["ん"]["romaji"] == found["ん"]["label"] == "n", path
        assert found["ン"]["romaji"] == found["ン"]["label"] == "n", path
