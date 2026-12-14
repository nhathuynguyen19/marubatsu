"""Regression feedback chip ngu canh + Admin loc (ban tien hoa main).

Chip snapshot luc mo: modal chi tiet > the Hoc > trang; payload
context_type/context_id that; Admin loc/hien context. Khong con icon
ngu canh feedback-context.js (da rollback #385 tren main).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYOUT_JS = (ROOT / "frontend/assets/layout.js").read_text(encoding="utf-8")
LAYOUT = (ROOT / "frontend/src/layout.html").read_text(encoding="utf-8")
SIDEBAR = (ROOT / "frontend/src/partials/sidebar.html").read_text(encoding="utf-8")
ADMIN = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")


def test_chip_snapshot_contexts():
    for marker in ("snapshotContext", "grammar_point", "foundation",
                   "kanji", "lookup_word", "kana", "study_word",
                   "feedbackContextChip", "feedbackContextClear"):
        assert marker in LAYOUT_JS or marker in SIDEBAR, marker
    assert "feedback-context.js" not in LAYOUT
    assert "fb-ctx-btn" not in LAYOUT_JS


def test_real_payload():
    assert "payload.context_type = fbContext.type" in LAYOUT_JS
    assert "payload.context_id = fbContext.id" in LAYOUT_JS


def test_admin_filter_and_labels():
    assert 'id="feedbackContextTypeFilter"' in ADMIN
    assert 'id="feedbackContextIdFilter"' in ADMIN
    assert "fbQs.set('context_type'" in ADMIN
    assert "fbQs.set('context_id'" in ADMIN
    assert "context_type=' + escFb(it.context_type)" in ADMIN
    assert "context_id=' + escFb(it.context_id)" in ADMIN
    assert "page=' + escFb(it.page_url)" in ADMIN
