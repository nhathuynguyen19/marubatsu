"""A010 regression: heading must not contain 'Hàng đợi'; dropdown kept."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend/src/content/study/index.html"
GEN = ROOT / "frontend/index.html"
CONTENT = ROOT / "frontend/content-only/study.html"


def test_heading_has_no_queue_word_dropdown_kept():
    for path in (SRC, GEN, CONTENT):
        s = path.read_text(encoding="utf-8")
        assert "Bài · Hàng đợi · Minimal" not in s, path
        assert '<p class="top-set-label">Bài · Minimal</p>' in s, path
        # lesson/queue dropdown itself stays usable
        assert 'id="deckFilterLabel"' in s, path
        assert 'id="deckFilterMenu"' in s, path
        assert 'id="lessonBadge"' in s, path
