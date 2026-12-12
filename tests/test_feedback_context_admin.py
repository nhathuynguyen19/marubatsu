"""Regression feedback context that sau V29 (thay mock PR324).

Khoa: icon 8 ngu canh, banner dataset, layout.js gui payload
context_type/context_id, Admin loc/hien context_type/context_id/page.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/assets/feedback-context.js").read_text(encoding="utf-8")
LAYOUT_JS = (ROOT / "frontend/assets/layout.js").read_text(encoding="utf-8")
LAYOUT = (ROOT / "frontend/src/layout.html").read_text(encoding="utf-8")
ADMIN = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")


def test_all_contexts_present():
    for ctx in ("study_word", "grammar_point", "lookup_word", "kanji",
                "kana", "ranking_entry", "profile_section", "page"):
        assert f"type: '{ctx}'" in JS, ctx
    assert "cardCornerActions" in JS
    assert "feedback-context.js" in LAYOUT


def test_banner_dataset_and_real_payload():
    assert "feedbackContextBanner" in JS
    assert "banner.dataset.contextType" in JS
    assert "banner.dataset.contextId" in JS
    assert "banner.dataset.contextLabel" in JS
    assert "payload.context_type = ctxBanner.dataset.contextType" in LAYOUT_JS
    assert "payload.context_id = ctxBanner.dataset.contextId" in LAYOUT_JS
    assert "[Ngữ cảnh: " in LAYOUT_JS
    assert "MOCK" not in JS


def test_admin_filter_and_labels():
    assert 'id="feedbackContextTypeFilter"' in ADMIN
    assert 'id="feedbackContextIdFilter"' in ADMIN
    assert "fbQs.set('context_type'" in ADMIN
    assert "fbQs.set('context_id'" in ADMIN
    assert "context_type=' + escFb(it.context_type)" in ADMIN
    assert "context_id=' + escFb(it.context_id)" in ADMIN
    assert "page=' + escFb(it.page_url)" in ADMIN


def test_icon_does_not_trigger_card():
    assert "stopPropagation" in JS
    assert "aria-label', 'Báo lỗi / Góp ý về mục này'" in JS
    assert ".fb-ctx-btn{width:44px;height:44px" in JS
    assert ".fb-ctx-face{width:32px;height:32px;border-radius:999px" in JS
