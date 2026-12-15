"""Regression: #writeCol tach thanh the Luyen viet rieng duoi #studyCard.

Chu tich chon mock 12/12: the hoc gon (ket thuc sau hang cham), phan
viet la section rieng ben duoi nhung van lien ket cung mot tu qua
dong noi + chip tu/bai/so dem cap nhat trong cung renderWord().
Giu id #writeCol + moi id con de JS viet/tour/Minimal khong doi.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
]

CHILD_IDS = [
    "studyToolbarRow2", "modeStroke", "modeFree", "resetWrite",
    "soundToggle", "soundState", "writeGrid", "wgrid",
    "writeStatus",
]


def _texts():
    return [(f, f.read_text(encoding="utf-8")) for f in FILES]


def test_writecol_is_separate_section_below_study_card():
    for f, s in _texts():
        card = s.index('id="studyCard"')
        grade = s.index('id="studyButtonRow"')
        write = s.index('id="writeCol"')
        empty = s.index('id="studyEmpty"')
        assert card < grade < write < empty, f
        # writeCol la section rieng, khong con div trong studyCard:
        # the hoc dong truoc dong noi/the viet.
        assert '<section id="writeCol"' in s, f
        assert '<div id="writeCol">' not in s, f
        between = s[grade:write]
        assert "</section>" in between, f
        # 15/12 the viet sach: bo dong noi/tieu de/chip, giu aria-label.
        assert 'id="writeLinkNote"' not in s, f
        assert 'id="writeCardTitle"' not in s, f
        assert 'id="writeWordChip"' not in s, f
        assert 'aria-label="Luyện viết"' in s, f


def test_writecol_child_ids_kept_unique():
    for f, s in _texts():
        for cid in CHILD_IDS:
            assert s.count(f'id="{cid}"') == 1, (f, cid)


def test_no_chip_update_js_left():
    for f, s in _texts():
        assert "updateWriteWordChip" not in s, f


def test_write_card_visibility_follows_study_card_and_minimal():
    for f, s in _texts():
        assert "function setWriteCardVisible(visible)" in s, f
        assert "setWriteCardVisible(true);" in s, f
        assert "setWriteCardVisible(false);" in s, f
        # Minimal an han the viet + dong noi; tat Minimal hien lai.
        assert "body.study-minimal #writeCol { display: none; }" in s, f
        assert 'id="writeLinkNote"' not in s, f


def test_write_card_border_is_uniform_without_left_accent():
    # Chu tich 13/12: khong thich vien nhan doc dam o canh trai the
    # Luyen viet; giu vien deu quanh the va bo goc rounded-2xl.
    for f, s in _texts():
        assert "border: 1px solid #E5E7EB" in s, f
        assert "border-left: 3px" not in s, f
        assert "border-left-color: #9DB8E8" not in s, f
        section = s[s.index('<section id="writeCol"'):]
        section = section[:section.index(">")]
        assert "rounded-2xl" in section, f
        assert "border" in section, f
