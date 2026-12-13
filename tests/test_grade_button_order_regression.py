"""Regression dao thu tu nut cham (Chu tich 13/12/2026).

Trinh tu loi: hang cham hien Thuoc 50-50 / Da thuoc / Chua thuoc
(trai sang phai). Sau sua: Chua thuoc / Thuoc 50-50 / Da thuoc o
moi trang thai du 3 nut; tu da tung thuoc chi Quen (trai) / Thuoc
(phai), an 50-50 — logic ever_known giu nguyen. Thu tu DOM cung la
thu tu focus Tab va aria-label di theo nhan (setGradeLabel cap nhat
ca aria-label khi doi Chua thuoc<->Quen, Da thuoc<->Thuoc).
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


def test_grade_buttons_dom_order_chua_half_da():
    for f, s in _texts():
        row = s.index('id="gradeRow"')
        again = s.index('data-grade="Chưa thuộc"', row)
        half = s.index('data-grade="Thuộc 50-50"', row)
        known = s.index('data-grade="Đã thuộc"', row)
        nxt = s.index('id="nextWord"', row)
        assert row < again < half < known < nxt, f
        # Moi nut dung mot lan trong hang cham.
        seg = s[row:nxt]
        assert seg.count('class="grade-btn ') == 3, f


def test_grade_buttons_aria_label_matches_label_and_updates():
    for f, s in _texts():
        for label in ("Chưa thuộc", "Thuộc 50-50", "Đã thuộc"):
            assert f'data-grade="{label}" aria-label="{label}"' in s, (f, label)
        # Doi nhan Quen/Thuoc phai doi ca aria-label, khong de aria cu.
        assert 'btn.setAttribute("aria-label", label);' in s, f


def test_half_button_visible_label_5050_aria_full():
    for f, s in _texts():
        row = s.index('id="gradeRow"')
        seg = s[row:s.index('id="nextWord"', row)]
        # Nhan hien thi gon dung "50/50" (Chu tich 13/12); data-grade va
        # aria-label giu day du "Thuoc 50-50" cho logic/trinh doc man hinh.
        assert 'data-grade="Thuộc 50-50" aria-label="Thuộc 50-50"' in seg, f
        assert '<span class="grade-label">50/50</span>' in seg, f
        assert '<span class="grade-label">Thuộc 50-50</span>' not in seg, f
        assert "grade-label-short" not in s, f
        # Thu tu nhan hien thi: Chua thuoc -> 50/50 -> Da thuoc.
        labels = [
            seg.index('<span class="grade-label">Chưa thuộc</span>'),
            seg.index('<span class="grade-label">50/50</span>'),
            seg.index('<span class="grade-label">Đã thuộc</span>'),
        ]
        assert labels == sorted(labels), f


def test_ever_known_still_only_quen_thuoc_half_hidden():
    for f, s in _texts():
        assert 'setGradeLabel(btnAgain, "Quên");' in s, f
        assert 'btnHard.classList.add("hidden")' in s, f
        assert 'setGradeLabel(btnGood, "Thuộc");' in s, f
        assert 'setGradeLabel(btnAgain, "Chưa thuộc");' in s, f
        assert 'btnHard.classList.remove("hidden")' in s, f
        assert 'setGradeLabel(btnGood, "Đã thuộc");' in s, f
        # Khong phim tat rieng cho nut cham: focus order = DOM order.
        assert "aria-keyshortcuts" not in s.split('id="gradeRow"')[1].split('id="nextWord"')[0], f
