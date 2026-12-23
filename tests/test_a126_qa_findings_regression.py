"""A126 QA findings: tablet counts overflow + kanji tile detail.

1. Home counts at 768px: 6 tiles in the ~500px content column forced
   min-content wider than the row -> 8px page overflow once real
   counts (2.961 / 1.199) rendered. Fix: 3 tiles/row on tablet,
   6 only from 1280px, minmax(0,1fr) + min-width:0 tiles.
2. Kanji row detail: bottom rows sat under the chatbot FAB / bottom
   nav on mobile so the tap never opened the detail modal. Fix:
   bottom clearance on the kanji main; modal wiring pinned.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOME_SRC = (ROOT / "frontend/src/content/home/index.html").read_text(encoding="utf-8")
HOME_GEN = (ROOT / "frontend/home.html").read_text(encoding="utf-8")
KANJI_SRC = (ROOT / "frontend/src/content/kanji/index.html").read_text(encoding="utf-8")
KANJI_GEN = (ROOT / "frontend/kanji.html").read_text(encoding="utf-8")


def test_counts_grid_no_tablet_overflow_src_and_generated():
    for text in (HOME_SRC, HOME_GEN):
        assert "grid-template-columns:repeat(2,minmax(0,1fr))" in text
        assert "@media(min-width:768px){.hm .counts{grid-template-columns:repeat(3,minmax(0,1fr))}}" in text
        assert "@media(min-width:1280px){.hm .counts{grid-template-columns:repeat(6,minmax(0,1fr))}}" in text
        assert ".hm .count{min-width:0;" in text
        # old 6-across-at-768 rule must be gone
        assert "@media(min-width:768px){.hm .counts{grid-template-columns:repeat(6,1fr)}}" not in text


def test_kanji_detail_clearance_and_modal_wiring():
    for text in (KANJI_SRC, KANJI_GEN):
        assert "pb-28 md:pb-10" in text
        assert "MarubatsuKanjiModal.open" in text
        assert "kanji-row" in text
    assert 'include "partials/kanji-modal.html"' in KANJI_SRC
    assert 'id="kanjiModal"' in KANJI_GEN
