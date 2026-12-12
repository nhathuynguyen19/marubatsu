"""Regression PR #265 tren V28: UI noi dung truong ngu phap moi.

V28 GrammarPointOut tra meaning_vi/formula/notes/tags/search_keywords/
examples_list/sort_order. UI the/modal phai doc cac truong nay (khong
chi ten cu short_meaning/label), tim kiem phu tags + search_keywords,
vi du doc sentence_jp/meaning_vi.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/grammar/index.html",
    ROOT / "frontend/ngu-phap.html",
    ROOT / "frontend/content-only/grammar.html",
]


def test_grammar_v28_fields_wired_in_ui():
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        assert "p.meaning_vi" in text, path
        assert "p.search_keywords" in text, path
        assert "p.examples_list" in text, path
        assert "e.sentence_jp" in text, path
        assert "e.meaning_vi" in text, path
        assert "tags.join" in text, path
        assert "sortOrder" in text, path
        assert 'id="grammarSearch"' in text, path
        assert 'id="grammarModal"' in text, path
