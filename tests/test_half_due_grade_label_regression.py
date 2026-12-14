"""Regression: half da toi han hien "Thuoc 50-50 · Den han".

Chu tich chot 23:13 14/12/2026: chi half + due moi them hau to;
half chua due giu "Thuoc 50-50", known due giu chi "Den han" xanh
troi, unknown due #717 giu "Chua thuoc · Den han", forgotten giu
nguyen khong tu doi. Khong doi queue/FSRS/logic cham/API/DB.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]


def _restore(s):
    fn = s[s.index("function restoreGradeStatus"):]
    return fn[:fn.index("function resetGradeUI")]


def test_half_due_label_exact_sequence():
    for f in FILES:
        s = f.read_text(encoding="utf-8")
        restore = _restore(s)
        # Trinh tu trong bo loc Den han: restore tu gradeCache phai xet
        # due rieng cho half, nhu unknown #717.
        assert (
            ': m === "half" ? (statsEntryDue(entry) '
            '? "Thuộc 50-50 · Đến hạn" : "Thuộc 50-50")'
        ) in restore, f
        # Known due giu nguyen chuan xanh troi: chi "Den han".
        assert (
            'm === "known" ? (statsEntryDue(entry) ? "Đến hạn" : "Đã thuộc")'
        ) in restore, f
        assert "Đã thuộc · Đến hạn" not in s, f
        # Unknown due #717 giu nguyen.
        assert (
            ': m === "unknown" ? (statsEntryDue(entry) '
            '? "Chưa thuộc · Đến hạn" : "Chưa thuộc")'
        ) in restore, f
        # Forgotten ngoai pham vi: khong tu doi nhan.
        assert ': m === "forgotten" ? "Quên"' in restore, f
        assert "Đã quên · Đến hạn" not in s, f


def test_half_due_keeps_half_color_and_due_filter_predicate():
    for f in FILES:
        s = f.read_text(encoding="utf-8")
        status = s[s.index("function setGradeStatus"):]
        status = status[:status.index("function setGradeLabel")]
        # Nhan dai van mau vang half, khong nham xanh troi known-due
        # hay do unknown-due.
        assert 'label === "Thuộc 50-50 · Đến hạn"' in status, f
        assert '"grade-status--half"' in status, f
        assert 'label === "Đến hạn" ? "grade-status--due"' in status, f
        assert 'label === "Chưa thuộc · Đến hạn"' in status, f
        # Bo loc Den han dung cung predicate FSRS that, khong doi queue.
        filt = s[s.index("function wordMatchesDeckFilter"):]
        filt = filt[:filt.index("function collectSelectedWords")]
        assert 'if (f === "due") return statsEntryDue(e);' in filt, f
