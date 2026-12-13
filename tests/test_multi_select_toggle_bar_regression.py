"""Regression: nut Chon nhieu bai nam trong #multiSelectBar (13/12).

Chu tich yeu cau chuyen #multiSelectToggle tu hang tieu de ke sach
xuong thanh tom tat #multiSelectBar, sau do chon thanh C phang 49px
(PR #413) thay thanh hop xanh dam cua PR #414. Khoa: dung mot nut,
nam trong bar truoc summary/clear/start, khong con o hang tieu de;
JS bat/tat che do, aria-pressed/o tick va summary giu nguyen.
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


def test_toggle_inside_multi_select_bar_only_once():
    for f, s in _texts():
        assert s.count('id="multiSelectToggle"') == 1, f
        shelf_title = s.index('id="shelfTitle"')
        book_grid = s.index('id="bookGrid"')
        bar = s.index('id="multiSelectBar"')
        toggle = s.index('id="multiSelectToggle"')
        summary = s.index('id="multiSelectSummary"')
        start = s.index('id="multiSelectStart"')
        clear = s.index('id="multiSelectClear"')
        # Khong con o hang tieu de ke (truoc bookGrid), nam trong bar.
        assert not (shelf_title < toggle < book_grid), f
        assert bar < toggle < summary < clear < start, f


def test_toggle_active_summary_and_click_behavior_kept():
    for f, s in _texts():
        assert 'id="multiSelectToggle" aria-pressed="false"><span class="ms-box"' in s, f
        assert 'msBox.textContent = multiSelectMode ? "✓" : "";' in s, f
        assert 'toggle.setAttribute("aria-pressed", multiSelectMode ? "true" : "false");' in s, f
        assert "sum.innerHTML = '<span class=\"ms-only-desktop\">Đã chọn ' + selectedLessonIds.length" in s, f
        assert 'msToggle.addEventListener("click", function () { loadUserInteracted = true; setMultiSelectMode(!multiSelectMode); });' in s, f
        assert 'id="multiSelectClear"' in s and "clearLessonSelection()" in s, f


def test_flat_bar_c_readable_both_themes():
    for f, s in _texts():
        # Thanh C phang: khong hop nen xanh dam, dashed border-top, 49px.
        assert "#multiSelectBar { display: flex;" in s, f
        assert "height: 49px;" in s, f
        assert "border-top: 1px dashed #E5E7EB;" in s, f
        assert "#multiSelectBar { background-color: #17352A" not in s, f
        assert '#multiSelectToggle[aria-pressed="true"] .ms-box { background: #16A34A;' in s, f
        assert "#multiSelectStart { padding: 0 16px; border: 0; border-radius: 999px;" in s, f
