"""WCAG 2.1.1 Keyboard + 4.1.2 Name/Role/Value — tay nam cot Ghi chep.

Exact-sequence loi: Tab toi #colGrip/#colGrip2 (button focus duoc)
-> ArrowRight/Left/Home/End khong doi do rong cot, trinh doc man
hinh khong biet vai slider/gia tri. Keo chuot/tay + bam track van
phai giu nguyen sau sua.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/add-words/index.html").read_text(encoding="utf-8")


def _grip_block():
    start = SRC.index("var colGrip = document.getElementById('colGrip');")
    end = SRC.index("window.addEventListener('resize'", start)
    return SRC[start:end]


def test_grips_are_sliders_with_value_attributes():
    for grip_id in ("colGrip", "colGrip2"):
        tag = SRC[SRC.index(f'id="{grip_id}"'):]
        tag = tag[:tag.index(">")]
        assert 'role="slider"' in tag, grip_id
        assert 'aria-orientation="horizontal"' in tag, grip_id
        assert "aria-valuemin" in tag, grip_id
        assert "aria-valuemax" in tag, grip_id
        assert "aria-valuenow" in tag, grip_id


def test_grip_values_stay_in_sync_with_column_widths():
    block = _grip_block()
    # Moi duong doi --wf/--rf (keo, bam track, ban phim, resize)
    # deu phai cap nhat aria-value* qua mot ham dong bo chung.
    assert "function syncGripAria" in block
    assert "aria-valuenow" in block
    assert "aria-valuetext" in block
    assert block.count("syncGripAria()") >= 3


def test_grips_operable_by_keyboard():
    block = _grip_block()
    assert "addEventListener('keydown'" in block
    for key in ("ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"):
        assert key in block, key
    # Shift = buoc lon; phim xu ly phai preventDefault de khong cuon trang.
    assert "shiftKey" in block
    assert "preventDefault" in block


def test_pointer_drag_and_track_click_still_work():
    block = _grip_block()
    assert "addEventListener('pointerdown'" in block
    assert "addEventListener('pointermove'" in block
    assert "colTrack.addEventListener('click'" in block
