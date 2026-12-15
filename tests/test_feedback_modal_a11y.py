"""Modal Góp ý giữ focus, báo lỗi/thành công và không gây iOS zoom."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTIAL = (ROOT / "frontend/src/partials/feedback-modal.html").read_text(encoding="utf-8")
LAYOUT = (ROOT / "frontend/assets/layout.js").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend/index.html").read_text(encoding="utf-8")


def test_feedback_dialog_semantics_and_mobile_controls():
    for html in (PARTIAL, GENERATED):
        assert 'id="feedbackModal"' in html
        assert 'aria-describedby="feedbackDesc"' in html
        assert 'id="feedbackDesc"' in html
        assert 'id="feedbackClose"' in html
        assert "width:44px;height:44px" in html
        assert 'id="feedbackMessage"' in html
        assert 'aria-describedby="feedbackError"' in html
        assert 'aria-invalid="false"' in html
        assert html.count("text-base md:text-sm") >= 2
        assert 'id="feedbackError" role="alert" aria-live="assertive"' in html
        assert 'id="feedbackSuccess"' in html
        assert 'role="status" aria-live="polite" tabindex="-1"' in html


def test_feedback_focus_trap_return_scroll_lock_and_states():
    assert "var feedbackReturnFocus = null;" in LAYOUT
    assert "var feedbackPreviousOverflow = '';" in LAYOUT
    assert "function trapFeedbackTab(e)" in LAYOUT
    assert "feedbackReturnFocus = document.activeElement;" in LAYOUT
    assert "document.body.style.overflow = 'hidden';" in LAYOUT
    assert "feedbackReturnFocus.focus();" in LAYOUT
    assert "document.body.style.overflow = feedbackPreviousOverflow;" in LAYOUT
    assert "msg.setAttribute('aria-invalid', 'true');" in LAYOUT
    assert "msg.setAttribute('aria-invalid', 'false');" in LAYOUT
    assert "ok.focus();" in LAYOUT
