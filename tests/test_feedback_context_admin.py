"""Regression rollback UI nut gop y theo ngu canh (Chu tich yeu cau).

Khoa: khong con icon/banner context da rollback; payload context chi
con qua Gop y profile/footer (#387 da duyet/deploy); giu migration/API
V29 va Admin loc/hien context_type/context_id/page.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYOUT_JS = (ROOT / "frontend/assets/layout.js").read_text(encoding="utf-8")
LAYOUT = (ROOT / "frontend/src/layout.html").read_text(encoding="utf-8")
ADMIN = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")


def test_context_ui_rolled_back():
    assert not (ROOT / "frontend/assets/feedback-context.js").exists()
    assert "feedback-context.js" not in LAYOUT
    assert "feedbackContextBanner" not in LAYOUT_JS
    assert "fb-ctx-btn" not in LAYOUT_JS
    assert "[Ngữ cảnh: " not in LAYOUT_JS


def test_admin_filter_and_labels_kept():
    assert 'id="feedbackContextTypeFilter"' in ADMIN
    assert 'id="feedbackContextIdFilter"' in ADMIN
    assert "fbQs.set('context_type'" in ADMIN
    assert "fbQs.set('context_id'" in ADMIN
    assert "context_type=' + escFb(it.context_type)" in ADMIN
    assert "context_id=' + escFb(it.context_id)" in ADMIN
    assert "page=' + escFb(it.page_url)" in ADMIN
