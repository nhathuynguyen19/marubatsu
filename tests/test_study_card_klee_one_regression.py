"""Regression: thẻ học dùng Klee One 600 thật, cỡ mobile 36px.

Chủ tịch chọn phương án E (Klee One 600) 01:20 15/12/2026 sau khi
font cũ khó nhìn: #wordForm dùng Noto Sans JP font-bold 700 nhưng
fonts.css chỉ tự host weight 400 -> faux-bold lem nét. Hotfix: cách
viết + cách đọc (#wordForm) dùng Klee One weight 600 thật tự host
subset woff2 unicode-range, cỡ clamp(36px, 9vw, 46px), không faux-bold.
"""
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_fonts_css_has_klee_one_600_subsets():
    css = _read("frontend/assets/fonts.css")
    blocks = re.findall(
        r"font-family:\s*'Klee One';[^}]*?font-weight:\s*600;[^}]*?"
        r"src:\s*url\(fonts/(klee-one-600-[\w-]+\.woff2)\)[^}]*?"
        r"unicode-range:\s*([^;]+);",
        css,
        re.S,
    )
    assert len(blocks) >= 5, "thiếu subset Klee One 600 trong fonts.css"
    for fname, _ranges in blocks:
        path = os.path.join(ROOT, "frontend/assets/fonts", fname)
        assert os.path.isfile(path) and os.path.getsize(path) > 1000, fname
    # kana phải nằm trong unicode-range (cách đọc)
    all_ranges = ",".join(r for _f, r in blocks)
    assert "U+3000-30FF" in all_ranges


def test_wordform_uses_klee_one_600_36px():
    for rel in ("frontend/src/content/study/index.html",
                "frontend/content-only/study.html"):
        html = _read(rel)
        m = re.search(r"#wordForm\s*\{([^}]*)\}", html)
        assert m, rel
        rule = m.group(1)
        assert "'Klee One'" in rule, rel
        assert "font-weight: 600" in rule, rel
        assert "clamp(36px, 9vw, 46px)" in rule, rel
        # không faux-bold: thẻ không còn class font-bold
        tag = re.search(r'id="wordForm" class="([^"]*)"', html)
        assert tag and "font-bold" not in tag.group(1), rel


def test_font_jp_surfaces_use_klee_one_600():
    """Modal Kanji + tra cuu/ngu phap/kana/kanji list dung .font-jp:
    Chu tich bo sung 01:42 15/12/2026 font trong modal Kanji nay nua.
    .font-jp phai la Klee One 600 that, khoa weight 600 tranh faux-bold
    (font-bold/extrabold tren face 600 duy nhat)."""
    cfg = _read("tools/tailwind.config.js")
    m = re.search(r"jp:\s*\[([^\]]*)\]", cfg)
    assert m and m.group(1).strip().startswith('\'"Klee One"\''), cfg[m.start():m.end()] if m else "no jp"
    inp = _read("tools/input.css")
    m = re.search(r"\.font-jp\s*\{([^}]*)\}", inp)
    assert m and "font-weight: 600" in m.group(1), "input.css .font-jp weight"
    app = _read("frontend/assets/app.css")
    m = re.search(r"\.font-jp\s*\{([^}]*)\}", app)
    assert m and '"Klee One"' in m.group(1), "app.css .font-jp Klee"


def test_kanji_modal_japanese_text_klee():
    partial = _read("frontend/src/partials/kanji-modal.html")
    for el_id in ("kanjiModalChar", "kanjiModalContext"):
        tag = re.search(r'id="%s" class="([^"]*)"' % el_id, partial)
        assert tag and "font-jp" in tag.group(1), el_id
    js = _read("frontend/assets/kanji-modal.js")
    # Am On/Kun: gia tri kana trong span font-jp rieng, nhan tieng Viet giu nguyen
    assert 'setRow("kanjiModalOn", "Âm On", item.on, true)' in js
    assert 'setRow("kanjiModalKun", "Âm Kun", item.kun, true)' in js
    assert '"kanji-modal-sibling font-jp"' in js
    assert "font-weight:700" not in js, "chip kanji faux-bold"
