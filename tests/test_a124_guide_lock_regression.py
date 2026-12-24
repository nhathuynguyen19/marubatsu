"""A124 reopened: guide modal locks outside interaction and touch swipe.

President 24/12: guide buttons must be tappable, nothing outside the
guide may be tapped, no hand swipe/scroll during guide, mobile copy
short without Ctrl/Shift, smaller mobile modal; kanji modal must not
error/disappear after a swipe. Overlay captures taps (pointer-events
auto + touch-action none, touchend fallback), card buttons stay
operable; chat bubble hidden during tour (blue >< overlap). Kanji
backdrop swipe-click is suppressed and page scroll is locked on
html+body while the modal is open.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
STUDY_FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]


def test_guide_overlay_blocks_outside_and_swipe():
    for f in STUDY_FILES:
        text = f.read_text(encoding="utf-8")
        assert "#studyTourOverlay { position: fixed; inset: 0; z-index: 110; display: none; pointer-events: auto; touch-action: none;" in text, f
        assert "#studyTourCard { position: fixed; z-index: 1; pointer-events: auto; touch-action: none;" in text, f
        # A124 z110 plan: touch-action:none locks swipe; no touchmove
        # preventDefault (Android tap cancellation), touchend fallback.
        assert '$("studyTourOverlay").addEventListener("touchmove"' not in text, f
        assert 'btn.addEventListener("touchend"' in text, f
        assert "body.study-tour-open #mbChatBubble { display: none !important; }" in text, f


def test_mobile_copy_short_no_desktop_shortcuts_smaller_modal():
    for f in STUDY_FILES:
        text = f.read_text(encoding="utf-8")
        assert text.count("bodyMobile:") == 9, f
        assert 'bodyMobile: "Chạm một quyển sách để học bài đó. Học nhiều bài:' in text, f
        mobile_bodies = [
            line for line in text.splitlines() if "bodyMobile:" in line
        ]
        assert all("Ctrl" not in line and "Shift" not in line for line in mobile_bodies), f
        assert "window.innerWidth <= 640 && step.bodyMobile" in text, f
        assert "#studyTourCard { width: min(300px, calc(100vw - 32px));" in text, f


def test_kanji_modal_swipe_lock():
    js = (ROOT / "frontend/assets/kanji-modal.js").read_text(encoding="utf-8")
    assert 'backdrop.style.touchAction = "none";' in js
    assert 'backdrop.addEventListener("touchmove"' in js
    assert "dx * dx + dy * dy > 100" in js
    assert 'document.documentElement.style.overflow = "hidden";' in js
    partial = (ROOT / "frontend/src/partials/kanji-modal.html").read_text(encoding="utf-8")
    assert "overscroll-behavior:contain;touch-action:pan-y" in partial
