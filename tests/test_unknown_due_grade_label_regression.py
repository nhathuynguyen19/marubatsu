"""Regression: unknown da toi han hien "Chua thuoc · Den han".

Chu tich chot 23:02 14/12/2026 tu anh ご協力 o bo loc Hang doi
"Den han" (Tu 1/380): nhan chi "Chua thuoc" khong noi ro vi sao tu
nam trong hang doi den han. Chi unknown + due moi them hau to;
unknown chua due giu "Chua thuoc", known due giu chi "Den han" xanh
troi #675, forgotten due giu nguyen ngoai pham vi; half due
sau nay Chu tich chot rieng 23:13 (test_half_due_grade_label).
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


def test_unknown_due_label_exact_sequence():
    for f in FILES:
        s = f.read_text(encoding="utf-8")
        restore = _restore(s)
        # Trinh tu trong bo loc Den han: restore tu gradeCache phai xet
        # due rieng cho unknown, khong chi known.
        assert (
            ': m === "unknown" ? (statsEntryDue(entry) '
            '? "Chưa thuộc · Đến hạn" : "Chưa thuộc")'
        ) in restore, f
        # Known due giu nguyen chuan #675: chi "Den han" xanh troi.
        assert (
            'm === "known" ? (statsEntryDue(entry) ? "Đến hạn" : "Đã thuộc")'
        ) in restore, f
        assert "Đã thuộc · Đến hạn" not in s, f
        # Ngoai pham vi #717: forgotten due khong tu doi nhan.
        assert ': m === "forgotten" ? "Quên"' in restore, f
        # Half due: Chu tich chot rieng 23:13, khoa o test half-due.
        assert ': m === "half" ? (statsEntryDue(entry) ? "Thuộc 50-50 · Đến hạn" : "Thuộc 50-50")' in restore, f
        assert "Đã quên · Đến hạn" not in s, f


def test_unknown_due_keeps_bad_color_and_due_filter_predicate():
    for f in FILES:
        s = f.read_text(encoding="utf-8")
        status = s[s.index("function setGradeStatus"):]
        status = status[:status.index("function setGradeLabel")]
        # Nhan dai van mau do Chua thuoc, khong nham xanh troi known-due.
        assert 'label === "Chưa thuộc · Đến hạn"' in status, f
        assert '"grade-status--bad"' in status, f
        assert 'label === "Đến hạn" ? "grade-status--due"' in status, f
        # Bo loc Den han dung cung predicate FSRS that.
        filt = s[s.index("function wordMatchesDeckFilter"):]
        filt = filt[:filt.index("function collectSelectedWords")]
        assert 'if (f === "due") return statsEntryDue(e);' in filt, f
