"""Regression: mat truoc chi cach viet, Minimal an dap an, hang cham tren vung viet.

Goc loi: PR #281 (2c14cde) ep meaningShown=true khi Minimal + dua hang
cham xuong duoi vung viet; PR #283 bo luoi hai cot nhung khong khoi
phuc hai diem nay. Test cu ma hoa sai spec (assert meaningShown=
minimalMode, grade row below mainGrid) nen khong bat duoc.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
]


def _texts():
    return [(f, f.read_text(encoding="utf-8")) for f in FILES]


def test_minimal_does_not_auto_show_answer():
    for f, s in _texts():
        assert "meaningShown = minimalMode" not in s, f
        assert "if (minimalMode && curWord()) { meaningShown = true" not in s, f
        assert "meaningShown = false;" in s, f


def test_front_scrubs_romaji_meaning_and_single_reading_copy():
    for f, s in _texts():
        assert 'romaEl.textContent = "…";' in s, f
        assert 'meanEl.textContent = "…";' in s, f
        assert s.count('class="copy-btn') == 1, f
        assert 'data-copy-field="reading"' in s, f
        for field in ("written", "romaji", "meaning"):
            assert f'data-copy-field="{field}"' not in s, (f, field)
        assert "answerReading" not in s, f  # cach doc thay the, khong ca hai


def test_grade_row_between_reading_card_and_writing():
    for f, s in _texts():
        face = s.index('id="wordFace"')
        grade = s.index('id="studyButtonRow"')
        write = s.index('id="writeCol"')
        assert face < grade < write, f
        assert "body.study-minimal #studyButtonRow { display: none" not in s, f
