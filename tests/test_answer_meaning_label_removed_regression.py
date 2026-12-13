"""Chu tich 13/12: bo #answerPanel > .answer-meaning-col > p
(nhan "Nghia"). Trinh tu: mo Hoc mat truoc -> hien dap an -> an lai,
sang/toi/Minimal: cot nghia + #answerMeaning van con, khong con
p.answer-label/CSS rieng, khong khoang trong thua. JS khong tham
chieu phan tu nay nen khong loi null."""
import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = ["frontend/src/content/study/index.html",
         "frontend/content-only/study.html", "frontend/index.html"]

def test_no_answer_label_p_or_css():
    for f in FILES:
        s = (ROOT / f).read_text(encoding="utf-8")
        assert '<p class="answer-label">' not in s, f
        assert "answer-label" not in s, f
        # Cot nghia va noi dung nghia giu nguyen
        assert '<div class="answer-meaning-col">' in s, f
        assert 'id="answerMeaningRow"' in s and 'id="answerMeaning"' in s, f
        # JS van cap nhat nghia nhu cu
        assert '$("answerMeaning")' in s, f

def test_no_answer_meaning_col_border_top_or_padding_top():
    """Chu tich 13/12: bo border-top + padding-top cua
    .answer-meaning-col (ke ca bien the .dark border-top-color),
    giu nguyen cot nghia va cac khai bao con lai."""
    import re
    for f in FILES:
        s = (ROOT / f).read_text(encoding="utf-8")
        assert "border-top: 1px solid #E5E7EB" not in s, f
        assert ".dark .answer-meaning-col { border-top-color" not in s, f
        for selector, body in re.findall(
                r"([^{}]*\.answer-meaning-col[^{}]*)\{([^{}]*)\}", s):
            assert "border-top" not in body, (f, selector, body)
            assert "padding-top" not in body, (f, selector, body)
        assert '<div class="answer-meaning-col">' in s, f
        assert 'id="answerMeaning"' in s, f
