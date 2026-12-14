"""Regression: nut Chon nhieu bai nam trong #multiSelectBar (13/12).

Chu tich yeu cau chuyen #multiSelectToggle tu hang tieu de ke sach
xuong thanh tom tat #multiSelectBar. Ban tien hoa thanh phang C 49px
(ke B + thanh C, rollback #597) giu nut trong thanh voi o tick .ms-box,
thu tu toggle -> summary -> clear -> start. Khoa: dung mot nut, nam
trong bar, khong con o hang tieu de; JS bat/tat che do, aria-pressed,
tick va summary giu nguyen. Kem khoa mau toi thanh tom tat
(darksummary-wt): nen trong suot thanh phang C, chu/nut xanh sang
#4ADE80 o dark, khong nen sang o lai trong dark.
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
        clear = s.index('id="multiSelectClear"')
        start = s.index('id="multiSelectStart"')
        # Khong con o hang tieu de ke (truoc bookGrid), nam trong bar.
        assert not (shelf_title < toggle < book_grid), f
        assert bar < toggle < summary < clear < start, f


def test_toggle_active_summary_and_click_behavior_kept():
    for f, s in _texts():
        assert 'id="multiSelectToggle" aria-pressed="false">' in s, f
        assert 'class="ms-box"' in s, f
        assert ('toggle.setAttribute("aria-pressed", '
                'multiSelectMode ? "true" : "false");') in s, f
        assert 'msBox.textContent = multiSelectMode ? "✓" : "";' in s, f
        assert "selectedWordCount()" in s, f
        assert "queueDenominator()" in s, f
        assert ('msToggle.addEventListener("click", function () { '
                'loadUserInteracted = true; '
                'setMultiSelectMode(!multiSelectMode); });') in s, f
        assert 'id="multiSelectClear"' in s, f


def test_multi_select_bar_dark_colors_kept():
    for f, s in _texts():
        assert "#multiSelectBar { display: flex;" in s, f
        assert "background: transparent;" in s, f
        assert ".dark #multiSelectBar { border-top-color: #2A2A2A; }" in s, f
        assert ".dark #multiSelectSummary { color: #4ADE80; }" in s, f
        assert ".dark #multiSelectClear { color: #4ADE80; }" in s, f
        assert '.dark #multiSelectToggle[aria-pressed="true"] { color: #4ADE80; }' in s, f
        assert ".dark .book.selected { box-shadow: 0 0 0 3px #7DD3A7" in s, f
        # Ban cu nen xanh nhat o lai trong dark khong duoc hoi sinh.
        assert "#multiSelectBar { background-color: #F0FDF4" not in s, f
