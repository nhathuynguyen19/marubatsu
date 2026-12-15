"""Regression: #cardFlipHint co nut x tat vinh vien (Chu tich 15/12 10:54).

Exact-sequence: thay hint + nut x -> bam x -> hint go han khoi layout
(display:none/remove, khong chừa khoang trong) -> reload van an
(localStorage tren may). Nut nho de bam, nhan truy cap ro, khong lech the.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]


def _texts():
    return [(f, f.read_text(encoding="utf-8")) for f in FILES]


def test_dismiss_button_markup_and_label():
    for f, s in _texts():
        assert 'id="cardFlipHintText"' in s, f
        assert 'id="cardFlipHintDismiss"' in s, f
        assert 'aria-label="Tắt gợi ý lật thẻ vĩnh viễn"' in s, f
        assert 'title="Tắt gợi ý này vĩnh viễn"' in s, f
        # Nut nam trong chinh dong hint, sau phan chu
        hint = s[s.index('id="cardFlipHint"'):]
        hint = hint[:hint.index("</p>")]
        assert hint.index("cardFlipHintText") < hint.index("cardFlipHintDismiss"), f


def test_dismiss_persists_and_removes_from_layout():
    for f, s in _texts():
        assert 'CARD_FLIP_HINT_DISMISS_KEY = "marubatsu-card-flip-hint-dismissed-v1"' in s, f
        assert 'localStorage.getItem(CARD_FLIP_HINT_DISMISS_KEY) === "1"' in s, f
        assert 'localStorage.setItem(CARD_FLIP_HINT_DISMISS_KEY, "1")' in s, f
        # showCardFlipHint ton trong trang thai da tat (reload/chuyen tab)
        assert "cardFlipHintDismissed()" in s, f
        # Bam x: go han khoi layout, khong chi mo/visibility
        assert "h.remove()" in s, f
        assert "#cardFlipHint.hidden { display: none; }" in s, f
        # Chu hint cap nhat vao span, khong ghi de nut x
        assert '$("cardFlipHintText")' in s, f


def test_dismiss_button_small_tappable_no_layout_growth():
    for f, s in _texts():
        assert "#cardFlipHintDismiss {" in s, f
        css = s[s.index("#cardFlipHintDismiss {"):]
        css = css[:css.index("}")]
        assert "width: 32px" in css and "height: 32px" in css, (f, css)
        # margin am doc: nut khong lam dong hint cao them, the khong lech
        assert "margin: -7px 0 -7px 2px" in css, (f, css)
        assert "#cardFlipHintDismiss:focus-visible" in s, f


def test_dismiss_tap_does_not_flip_card():
    # Bam x (target la SVG/path trong nut) khong duoc lat the lo dap an:
    # cu chi phai bo qua moi phan tu con cua button/a/input/select/textarea.
    for f, s in _texts():
        assert 'e.target.closest("button, a, input, select, textarea, #writeGrid, #gradeRow")' in s, f
