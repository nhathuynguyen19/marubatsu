"""Nut X / nut tron toan site phai vuong deu 40-44px (Chu tich
14:58 13/12/2026: nut dong modal Kanji oval doc 16x44 vi w-11
khong co trong app.css da build, feedbackContextClear 7x16 vi
w-7/h-7 thieu). Khoa class dung chung + tung selector, khong dua
vao utility Tailwind chua build."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(p):
    return (ROOT / p).read_text(encoding="utf-8")


def test_shared_round_icon_css_in_input_and_built():
    for f in ("tools/input.css", "frontend/assets/app.css"):
        css = read(f)
        for cls, size in ((".round-icon-btn {", "44px"),
                          (".round-icon-btn-40 {", "40px"),
                          (".square-icon-btn-40 {", "40px")):
            i = css.index(cls)
            block = css[i:i + 220]
            assert f"width: {size}" in block, (f, cls)
            assert f"height: {size}" in block, (f, cls)
            assert f"flex: 0 0 {size}" in block, (f, cls)
            assert "aspect-ratio: 1 / 1" in block, (f, cls)
        # Khong dat display trong class dung chung: pha .hidden/md:hidden
        i = css.index(".round-icon-btn {")
        assert "display:" not in css[i:css.index(".square-icon-btn-40")]


CASES = [
    ("frontend/src/partials/kanji-modal.html", "kanjiModalClose",
     "round-icon-btn"),
    ("frontend/src/content/foundations/index.html",
     "foundationModalClose", "round-icon-btn"),
    ("frontend/src/content/grammar/index.html", "grammarModalClose",
     "round-icon-btn"),
    ("frontend/src/content/kana/index.html", "kanaModalClose",
     "round-icon-btn"),
    ("frontend/src/content/lookup/index.html", "wordModalClose",
     "round-icon-btn"),
    ("frontend/src/content/profile/index.html", "deleteModalClose",
     "round-icon-btn"),
    ("frontend/src/partials/feedback-modal.html", "feedbackClose",
     "round-icon-btn-40"),
    ("frontend/src/partials/feedback-modal.html", "feedbackContextClear",
     "round-icon-btn-40"),
    ("frontend/src/partials/header.html", "themeToggleMobile",
     "round-icon-btn-40"),
    ("frontend/src/partials/header.html", "collapseBtn",
     "square-icon-btn-40"),
    ("frontend/src/content/login/index.html", "togglePassword",
     "round-icon-btn-40"),
    ("frontend/src/content/study/index.html", "multiSelectHintClose",
     "round-icon-btn-40"),
    ("frontend/assets/auth.js", "avatarBtn", "round-icon-btn-40"),
    ("frontend/src/partials/header-landing.html", "themeToggleMobile",
     "round-icon-btn"),
]


def test_each_round_button_uses_shared_class():
    for f, sel, cls in CASES:
        s = read(f)
        windows = []
        start = 0
        while True:
            i = s.find(sel, start)
            if i < 0:
                break
            windows.append(s[max(0, i - 200):i + 400])
            start = i + 1
        assert any(cls in w for w in windows), (f, sel)
        window = next(w for w in windows if cls in w)
        # Khong con dua vao utility kich thuoc chua build
        assert "w-11 h-11" not in window, (f, sel)
        assert "w-7 h-7" not in window, (f, sel)


def test_pill_buttons_untouched():
    # Nut pill/chu nhat co chu dich giu nguyen
    sidebar = read("frontend/src/partials/sidebar.html")
    assert "side-theme-pill" in sidebar
    study = read("frontend/src/content/study/index.html")
    assert ".card-bubble-btn { width: 44px; height: 44px" in study
    assert "#copyWordBtn .bubble-face { border-radius: 7px; }" in study
