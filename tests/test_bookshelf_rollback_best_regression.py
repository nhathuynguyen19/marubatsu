"""Regression rollback #bookshelfCard ve ban tot nhat (Chu tich 10:10 14/12).

Trinh tu loi: A2-3 desktop grid gian cach loi, khoang trong lon giua
hang, dropdown khoa bi che/cat chu. Ban tot nhat da QA live 22/22 la
ke B 5:7 + thanh chon nhieu C phang 49px o main 0a5a333 (PR #406/#413,
release #426), truoc skeleton/min-height 344-352px + dropdown ep
74/92px cua CLS #562 va truoc luoi co dinh 8x80px tren dev.
Khoa: sach 5:7 max 64px gap 12 auto-fill 1fr, ribbon phai/tick trai,
thanh C 49px toggle trong thanh, khong skeleton/min-height/shelfHint,
dropdown khoa be rong tu nhien min-w-[92px] khong ep 74/92px.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["frontend/src/content/study/index.html", "frontend/index.html",
         "frontend/content-only/study.html"]


def texts():
    return [(f, (ROOT / f).read_text(encoding="utf-8")) for f in FILES]


def test_bookshelf_best_b_grid_5_7_fill():
    for f, s in texts():
        assert 'id="bookGrid" class="grid"' in s, f
        assert "#bookGrid { width: 100%;" in s, f
        assert ("grid-template-columns: repeat(auto-fill, "
                "minmax(min(56px, 100%), 1fr));") in s, f
        assert "gap: 12px; }" in s, f
        assert "max-width: 64px;" in s, f
        assert "aspect-ratio: 5 / 7;" in s, f
        assert ".book-kd" in s and ".book-rk" in s, f
        assert "book-ribbon" in s, f
        # Tick trai, bookmark phai.
        assert ".book .book-check { position: absolute; top: -7px; left: -7px;" in s, f
        # Khong con luoi co dinh gay gian/don trai.
        assert "repeat(8, 80px)" not in s, f
        assert "minmax(64px, 80px)" not in s, f
        assert "grid-cols-5 md:grid-cols-8" not in s, f


def test_bookshelf_no_cls_skeleton_minheight_dropdown_squeeze():
    for f, s in texts():
        assert "book-skeleton" not in s, f
        assert "#bookGrid { min-height:" not in s, f
        assert "#bookshelfCard .dropdown { width: 74px; }" not in s, f
        assert "#bookshelfCard .dropdown { width: 92px; }" not in s, f
        assert 'id="shelfHint"' not in s, f
        # Dropdown khoa giu be rong tu nhien, nhan A2-3 khong bi cat.
        assert 'id="courseLabel"' in s and "min-w-[92px]" in s, f


def test_multiselect_flat_c_bar_toggle_inside():
    for f, s in texts():
        bar = s.index('id="multiSelectBar"')
        toggle = s.index('id="multiSelectToggle"')
        summary = s.index('id="multiSelectSummary"')
        clear = s.index('id="multiSelectClear"')
        start = s.index('id="multiSelectStart"')
        assert bar < toggle < summary < clear < start, f
        assert "height: 49px;" in s, f
        assert "#multiSelectBarSlot { box-sizing: border-box; min-height: 49px" in s, f
        assert 'class="ms-box"' in s, f
        # Counts dong giu nguyen trong renderMultiSelectBar.
        assert "selectedWordCount()" in s, f
        assert "queueDenominator()" in s, f
