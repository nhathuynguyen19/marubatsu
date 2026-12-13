"""Regression Ngu phap nut Xem them (Chu tich chot 13/12/2026).

320 diem render toan bo lam trang rat dai; hien 20 the dau, nut
"Xem them" cong 20/lan. Tim/loc van tren toan tap trong bo nho,
doi tim/loc reset ve 20, deep link ?id= mo du so the chua diem do.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/grammar/index.html",
    ROOT / "frontend/ngu-phap.html",
    ROOT / "frontend/content-only/grammar.html",
]


def test_grammar_load_more_controls_and_slice():
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        for element_id in ("grammarLoadMoreWrap", "grammarLoadMore", "grammarShownInfo"):
            assert f'id="{element_id}"' in text, (path, element_id)
        assert "var GRAMMAR_PAGE_SIZE = 20;" in text, path
        assert "var visibleCount = GRAMMAR_PAGE_SIZE;" in text, path
        assert "shown = shown.slice(0, visibleCount);" in text, path
        assert "visibleCount += GRAMMAR_PAGE_SIZE;" in text, path
        assert "Đang hiện " in text, path


def test_grammar_load_more_reset_and_deep_link():
    src = FILES[0].read_text(encoding="utf-8")
    # Doi khoa/bai/tim kiem deu reset ve 20 the dau.
    assert src.count("visibleCount = GRAMMAR_PAGE_SIZE;") >= 4
    # Deep link ?id= mo du so the de diem do co trong DOM + modal.
    assert "if (deepIdx >= visibleCount) visibleCount = deepIdx + 1;" in src
    # Phu de dem theo tong ket qua loc, khong theo so the dang hien.
    assert "updateSubtitle(totalShown);" in src
