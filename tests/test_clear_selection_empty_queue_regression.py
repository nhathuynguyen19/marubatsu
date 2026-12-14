"""Regression: Bo chon het tai cho, khong tai lai trang (11/12).

Ban goc clearselect giu deck hien tai khi bo chon het. Chuan tien hoa
sau do (chon 1/nhieu bai cap nhat hang doi ngay, bo chon het thi hang
doi trong) thay the: clearLessonSelection xoa selectedLessonIds, tat
multiSelectMode va applyQueue() ngay tai cho — khong selectLesson dung
lai deck cu, khong location.reload/assign. Nut clear preventDefault.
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


def test_clear_selection_empties_queue_in_place():
    for f, s in _texts():
        i = s.index("function clearLessonSelection()")
        body = s[i:s.index("\n  }", i)]
        assert "selectedLessonIds = [];" in body, f
        assert "multiSelectMode = false;" in body, f
        assert "return applyQueue();" in body, f
        for forbidden in ("selectLesson(", "location.reload",
                          "location.assign", "renderBookshelf();\n    var link"):
            assert forbidden not in body, (f, forbidden)


def test_clear_button_prevent_default_no_reload():
    for f, s in _texts():
        assert ('msClear.addEventListener("click", function (ev) { '
                'if (ev) ev.preventDefault(); loadUserInteracted = true; '
                'clearLessonSelection(); });') in s, f
        assert "queue_empty = selectedLessonIds.length === 0;" in s, f
