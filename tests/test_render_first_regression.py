"""Regression fix-render-first: trang Hoc render tu cache ngay.

Khoa phan con thieu cua branch cu fix-render-first 3a21edae (phan
loadCatalog renderFirst + catalog-updated da khoa o
test_cache_kanojo_guest_delta, getLessonCharacters cache-first o
test_study_front_regression):
- Study goi loadCatalog voi renderFirst: true (khong chan nap hoc
  cho version/delta).
- Timeout cho push luc mo trang 2s (khong quay lai 8s chan render).
- Generated study.html giu ca hai.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY_SRC = ROOT / "frontend/src/content/study/index.html"
STUDY_GEN = ROOT / "frontend/content-only/study.html"


def test_study_loads_catalog_render_first():
    for path in (STUDY_SRC, STUDY_GEN):
        text = path.read_text(encoding="utf-8")
        assert "renderFirst: true" in text, path
        assert "loadCatalog({" in text, path


def test_open_push_timeout_is_two_seconds():
    for path in (STUDY_SRC, STUDY_GEN):
        text = path.read_text(encoding="utf-8")
        assert "AUTO_SYNC_OPEN_TIMEOUT_MS = 2000" in text, path
        assert "AUTO_SYNC_OPEN_TIMEOUT_MS = 8000" not in text, path


def test_catalog_updated_listener_present():
    for path in (STUDY_SRC, STUDY_GEN):
        text = path.read_text(encoding="utf-8")
        assert 'addEventListener("marubatsu:catalog-updated"' in text, path
