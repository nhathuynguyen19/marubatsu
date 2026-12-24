"""A125: tour overlay must not block operating highlighted target.

President screenshot step 2/9 mobile: books/buttons unresponsive because
#studyTourOverlay fixed inset-0 z-80 captured all taps. Overlay is now
pointer-events:none, card auto; chat bubble hidden during tour so its
mascot does not overlap Học bar; step 2 frame exact #bookGrid rect and
copy is mobile-first (Ctrl/Shift demoted to desktop sentence).
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]


def test_overlay_click_through_card_operable():
    for f in FILES:
        text = f.read_text(encoding="utf-8")
        assert "#studyTourOverlay { position: fixed; inset: 0; z-index: 110; display: none; pointer-events: auto; touch-action: none;" in text, f  # A124 reopened: block outside, buttons tappable
        assert "#studyTourCard { position: fixed; z-index: 1; pointer-events: auto;" in text, f
        assert "body.study-tour-open #mbChatBubble { display: none !important; }" in text, f
        assert "body.study-tour-open #loadNotice { bottom: auto !important; top: 12px; pointer-events: none; }" in text, f


def test_step2_exact_frame_mobile_first_copy():
    for f in FILES:
        text = f.read_text(encoding="utf-8")
        assert '{ sel: "#bookGrid", exactSpot: true,' in text, f
        assert "if (!step.exactSpot && spotBottom0 - spotTop0 > maxSpotH)" in text, f
        assert "Chạm một quyển sách để học bài đó" in text, f
        assert "Trên máy tính, giữ Ctrl" in text, f
