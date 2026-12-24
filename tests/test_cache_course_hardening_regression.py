"""Cache/course-label hardening (President approved 24/12/2026).

Latent risks from the stuck-card incident review
(workspace/checkpoints/live-stuck-kega-20261224/REVIEW-17afeacc.md):

1. Returning pre-A126 cache whose current card is a hard-deleted
   duplicate: catalog-updated must prune it (not retain the current
   card), advance to the next alive card, render, and persist the
   corrected state so reload cannot return to a nonexistent ID.
2. Course label: catalog-updated (and the stale-catalog error path)
   must render the course menu/label, so it cannot stay
   "Đang tải khóa học…" while a card is visible.
3. Stale-data notice: carries error code "stale-catalog" (dataset +
   console log), clears on successful delta/catalog, and retries
   once after a service-worker controllerchange.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY_SRC = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
STUDY_GEN = (ROOT / "frontend/index.html").read_text(encoding="utf-8")


def _catalog_updated_handler(text):
    start = text.index('window.addEventListener("marubatsu:catalog-updated"')
    end = text.index('window.addEventListener("marubatsu:lesson-characters-ready"', start)
    return text[start:end]


def test_deleted_current_card_pruned_advance_persist():
    for text in (STUDY_SRC, STUDY_GEN):
        handler = _catalog_updated_handler(text)
        # Current card is no longer retained when hard-deleted.
        assert "alive[w.id] ||\n              (cur && String(w.id) === String(cur.id))" not in handler
        assert "return !w || w.custom_word_id || alive[w.id];" in handler
        assert "var curDeleted = !!(cur && !cur.custom_word_id && !alive[cur.id]);" in handler
        # Advance (same index = next alive, clamped) + render + persist.
        assert "else if (curIdx >= words.length) curIdx = Math.max(0, words.length - 1);" in handler
        assert "if (curDeleted) {" in handler
        assert "renderWord();" in handler
        assert "if (curWord()) saveStudyState(); else saveQueueState();" in handler


def test_course_label_rendered_on_catalog_updated_and_stale_path():
    for text in (STUDY_SRC, STUDY_GEN):
        handler = _catalog_updated_handler(text)
        assert "renderBookshelf();\n          renderCourseMenu();" in handler
        assert "if (courses.length) renderCourseMenu();" in handler
        # Stale-catalog error path also re-renders the label.
        assert text.count("if (curCourse) renderCourseMenu();") >= 2


def test_stale_notice_error_code_clear_and_controllerchange_retry():
    for text in (STUDY_SRC, STUDY_GEN):
        assert 'var loadNoticeCode = "";' in text
        assert "function showLoadNotice(text, retry, code)" in text
        assert "n.box.dataset.errorCode = loadNoticeCode;" in text
        assert text.count(
            'showLoadNotice("Chưa cập nhật được · dùng dữ liệu đã lưu", false, "stale-catalog")'
        ) == 2
        assert "[write] stale-catalog:" in text
        # Cleared on successful delta/catalog, not only auto-hide.
        assert "function clearStaleCatalogNotice()" in text
        handler = _catalog_updated_handler(text)
        assert "clearStaleCatalogNotice();" in handler
        assert text.count("clearStaleCatalogNotice();") >= 2
        # Retry exactly once after SW controllerchange.
        assert "staleRetryAfterControllerChange" in text
        assert 'navigator.serviceWorker.addEventListener("controllerchange"' in text
        assert 'loadNoticeCode !== "stale-catalog" || staleRetryAfterControllerChange' in text
