"""Regression thanh chon nhieu phuong an C phang (Chu tich chon 13/12).

Khoa: toggle nam trong #multiSelectBar (phan tu dau), thanh phang
khong hop cao 49px mot hang nowrap, nut cham 44px, Hoc vien thuoc,
summary rut gon mobile, chieu cao slot co dinh 49px khong nhay.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/study/index.html").read_text()


def test_toggle_inside_bar_first():
    bar = SRC.index('id="multiSelectBar"')
    toggle = SRC.index('id="multiSelectToggle"')
    summary = SRC.index('id="multiSelectSummary"')
    clear = SRC.index('id="multiSelectClear"')
    start = SRC.index('id="multiSelectStart"')
    assert bar < toggle < summary < clear < start
    assert SRC.count('id="multiSelectToggle"') == 1


def test_flat_bar_49_nowrap():
    m = re.search(r"#multiSelectBar \{([^}]*)\}", SRC)
    assert m
    css = m.group(1)
    assert "height: 49px" in css
    assert "flex-wrap: nowrap" in css
    assert "background: transparent" in css
    assert "border-top: 1px dashed" in css
    assert "#multiSelectBarSlot { box-sizing: border-box; min-height: 49px" in SRC
    assert "min-height: 104px" not in SRC


def test_buttons_44_and_pill_start():
    assert "#multiSelectBar > button { height: 44px" in SRC
    m = re.search(r"#multiSelectStart \{([^}]*)\}", SRC)
    assert m and "border-radius: 999px" in m.group(1)
    m = re.search(r"#multiSelectToggle \{([^}]*)\}", SRC)
    assert m and "border: 1.5px solid transparent" in m.group(1)
    assert '.ms-box' in SRC
    assert '#multiSelectToggle[aria-pressed="true"] .ms-box' in SRC


def test_summary_compact_mobile_and_js():
    assert "ms-only-mobile" in SRC and "ms-only-desktop" in SRC
    assert 'sum.innerHTML' in SRC
    assert '" bài<br>"' in SRC
    assert 'toggle.querySelector(".ms-box")' in SRC
    assert 'toggle.textContent = multiSelectMode' not in SRC
