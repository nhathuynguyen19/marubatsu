"""Modal Kanji dung chung giu focus, khoa cuon va khong mat focus khi doi chu."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTIAL = (ROOT / "frontend/src/partials/kanji-modal.html").read_text(encoding="utf-8")
JS = (ROOT / "frontend/assets/kanji-modal.js").read_text(encoding="utf-8")
KANJI_PAGE = (ROOT / "frontend/src/content/kanji/index.html").read_text(encoding="utf-8")
GENERATED = [
    (ROOT / "frontend/index.html").read_text(encoding="utf-8"),
    (ROOT / "frontend/kanji.html").read_text(encoding="utf-8"),
]


def test_kanji_dialog_semantics_and_close_touch_target():
    for html in [PARTIAL, *GENERATED]:
        assert 'id="kanjiModal"' in html
        assert 'role="dialog"' in html
        assert 'aria-modal="true"' in html
        assert 'aria-labelledby="kanjiModalChar"' in html
        assert 'aria-describedby="kanjiModalMeaning kanjiModalMeta"' in html
        assert 'id="kanjiModalClose"' in html
        assert "width:44px;height:44px" in html


def test_kanji_focus_trap_scroll_lock_and_sibling_focus():
    assert "var previousOverflow = null;" in JS
    assert "function trapKanjiModalTab(e)" in JS
    assert "function focusableInKanjiModal()" in JS
    assert 'document.body.style.overflow = "hidden";' in JS
    assert "document.body.style.overflow = previousOverflow;" in JS
    assert 'e.key === "Tab"' in JS
    assert "trapKanjiModalTab(e);" in JS
    # Chuyen chu anh em dung lai nut vua bam sau khi render lai danh sach,
    # khong de focus roi ve body vi nut cu bi thay.
    assert "focusSiblingAfterOpen: true" in JS
    assert "opts.focusSiblingAfterOpen" in JS
    assert 'wrap.querySelector(\'[aria-current="true"]\')' in JS
    # Hang Kanji mo modal phai dung duoc bang ban phim va nhan tra focus.
    assert "li.tabIndex = 0;" in KANJI_PAGE
    assert "li.setAttribute('role', 'button');" in KANJI_PAGE
    assert "li.setAttribute('aria-label'" in KANJI_PAGE
    assert "li.addEventListener('keydown'" in KANJI_PAGE
    assert "e.key === 'Enter' || e.key === ' '" in KANJI_PAGE
    assert ".kanji-row:focus-visible" in KANJI_PAGE
