"""A124 reopened: guide locks outside/swipe, buttons/target operable; kanji swipe safe."""
import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
STUDY = [ROOT/"frontend/src/content/study/index.html", ROOT/"frontend/index.html", ROOT/"frontend/content-only/study.html"]

def test_guide_lock_and_mobile_copy():
    for f in STUDY:
        t=f.read_text(encoding="utf-8")
        assert "z-index: 95; display: none; pointer-events: none; touch-action: none" in t
        assert "body.study-tour-open { overflow: hidden !important; overscroll-behavior: none; }" in t
        assert "function tourBlockOutside(e)" in t
        assert '["pointerdown", "click"]' in t
        assert 'document.addEventListener("touchmove", tourBlockSwipe' in t
        assert t.count("mobileBody:") >= 9
        assert "width: min(300px, calc(100vw - 20px))" in t
        assert "card.contains(e.target)" in t
        assert "el.contains(e.target)" in t

def test_kanji_modal_swipe_safe():
    partial=(ROOT/"frontend/src/partials/kanji-modal.html").read_text(encoding="utf-8")
    js=(ROOT/"frontend/assets/kanji-modal.js").read_text(encoding="utf-8")
    assert "touch-action:none;overscroll-behavior:contain" in partial
    assert "max-height:calc(100dvh - 32px);overflow-y:auto" in partial
    assert "Math.hypot(e.clientX - downX, e.clientY - downY)" in js
    assert "if (moved <= 10) close();" in js
    assert 'backdrop.addEventListener("touchmove"' in js
