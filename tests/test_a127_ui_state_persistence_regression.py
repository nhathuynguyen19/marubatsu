"""A127 regression: UI state persists in browser + URL on every tab.

President 23/12/2026: all UI state must survive tab switch/return,
reload and back/forward (example: Kanji course A2 filter + search
keyword vanished). Contract: shared helper asset loaded by layout,
each stateful page loads/saves its fields, generated pages carry the
same wiring, and no password field is ever persisted.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend/src/content"
GEN = ROOT / "frontend"
CONTENT = ROOT / "frontend/content-only"

# page slug -> (src dir, generated file, content-only file or None)
PAGES = {
    "kanji": ("kanji", "kanji.html", "kanji.html"),
    "grammar": ("grammar", "ngu-phap.html", "grammar.html"),
    "foundations": ("foundations", "kien-thuc-nen.html",
                    "foundations.html"),
    "lookup": ("lookup", "tra-cuu.html", "lookup.html"),
    "add-words": ("add-words", "bo-sung-tu-vung.html", "add-words.html"),
    "ranking": ("ranking", "xep-hang.html", "ranking.html"),
    "kana": ("kana", "bang-chu-cai.html", "kana.html"),
    "admin": ("admin", "quan-tri.html", "admin.html"),
}


def test_helper_asset_contract():
    helper = (ROOT / "frontend/assets/ui-state.js").read_text(
        encoding="utf-8")
    assert "marubatsu-ui-state-v1:" in helper
    assert "MarubatsuUiState" in helper
    assert "replaceState" in helper
    # helper must never touch credentials
    assert "password" not in helper.lower()
    assert "token" not in helper.lower()
    layout = (ROOT / "frontend/src/layout.html").read_text(
        encoding="utf-8")
    assert 'src="assets/ui-state.js"' in layout


def test_each_stateful_page_loads_and_saves_state():
    for page, (src_dir, gen_file, content_file) in PAGES.items():
        paths = [SRC / src_dir / "index.html", GEN / gen_file]
        if content_file:
            paths.append(CONTENT / content_file)
        for path in paths:
            s = path.read_text(encoding="utf-8")
            assert "MarubatsuUiState" in s, (page, path)
            assert ".load(" in s or "load('" in s or 'load("' in s, \
                (page, path)
            assert ".save(" in s, (page, path)
            assert "syncUrl" in s, (page, path)


def test_kanji_example_fields_persisted():
    s = (SRC / "kanji/index.html").read_text(encoding="utf-8")
    for field in ("course", "lesson", "stroke", "page", "q"):
        assert field in s
    assert "persistKanjiState" in s
    # restored page must not be clamped to 1 before data arrives
    assert "dataLoaded && currentPage > totalPages" in s


def test_no_password_persistence_anywhere():
    for page, (src_dir, _gen, _content) in PAGES.items():
        s = (SRC / src_dir / "index.html").read_text(encoding="utf-8")
        for line in s.splitlines():
            if "MarubatsuUiState.save" in line or "persist" in line:
                assert "assword" not in line, (page, line)
