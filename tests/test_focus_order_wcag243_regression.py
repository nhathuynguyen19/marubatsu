"""WCAG 2.4.3 Focus Order: thu tu Tab theo trinh tu thi giac/logic,
focus khong roi ve BODY khi noi dung dong thay doi.

Ra 16/12/2026 (Playwright exact-sequence, du lieu gia/stub) thay:
- #gradeRollback/.mini-rollback co class hidden nhung CSS display:flex
  de len .hidden -> luon hien + luon la diem dung Tab du chua cham gi,
  bam vao mo xac nhan hoan tac rong.
- Cham bang ban phim: hang cham an (visibility) -> focus roi BODY,
  tu chuyen xong van BODY, phai Tab lai tu dau.
- Hoan tac (Yes) xong hop xac nhan an -> focus roi BODY (Hoc + mini).
- Phan trang Tra cuu/Ghi chep/Admin bang ban phim: nut bi dung lai DOM
  -> focus roi BODY.
- Mo chatbot khi khach (form an): focus phan tu dau tien trong panel
  ke ca tay nam sheet dang an o desktop -> focus roi BODY.
Dung san: skip link -> main -> noi dung; modal/menu/drawer mo-dong tra
focus; khong tabindex duong; sidebar/bottomnav/header theo DOM.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
LOOKUP = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")
ADD = (ROOT / "frontend/src/content/add-words/index.html").read_text(encoding="utf-8")
ADMIN = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")
CHATBOT = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def test_rollback_hidden_actually_hidden():
    assert "#gradeRollback.hidden" in STUDY
    assert ".mini-rollback.hidden" in LOOKUP


def test_keyboard_grade_keeps_and_restores_focus():
    # Chi khi cham bang ban phim (click detail 0): focus sang nut Tiep
    # trong luc cho tu chuyen, tu chuyen xong tra ve nut cham tuong duong
    # neu nguoi dung chua Tab di noi khac.
    assert "gradeFocusRestore" in STUDY
    seg = STUDY.split('document.querySelectorAll(".grade-btn").forEach(function (btn) {')[1]
    seg = seg.split("function studyRollbackGrade()")[0]
    assert "detail === 0" in seg and "gradeFocusRestore" in seg
    seg = STUDY.split("function armGradeAdvanceTimer()")[1].split(
        "function pauseRequeueCountdown()")[0]
    assert "restoreGradeFocusAfterAdvance" in seg
    seg = STUDY.split("function restoreGradeFocusAfterAdvance()")[1].split(
        "function armGradeAdvanceTimer()")[0]
    assert "nextWord" in seg and "document.body" in seg


def test_rollback_yes_returns_focus():
    seg = STUDY.split("function studyRollbackGrade()")[1].split(
        "var rbBtn = $(\"gradeRollback\");")[0]
    assert "focusAfterRollback" in seg
    seg = LOOKUP.split("function miniRollbackGrade(){")[1].split(
        "document.getElementById('miniRollback').addEventListener")[0]
    assert "focusAfterMiniRollback" in seg


def test_pagination_keyboard_focus_not_lost():
    for src in (LOOKUP, ADD):
        seg = src.split("function pageButton(")[1].split("return b;")[0]
        assert "detail === 0" in seg and "focus(" in seg
    seg = ADMIN.split("function pageButton(")[1].split("function renderPager(")[0]
    assert "detail === 0" in seg and "focusCurrent" in seg
    seg = ADMIN.split("function renderPager(")[1].split(
        "/* Dropdown so muc/trang")[0]
    assert "focusCurrent" in seg and "aria-current" in seg and "focus(" in seg


def test_chatbot_open_focuses_first_visible():
    seg = CHATBOT.split("function setFloatOpen(open, focus)")[1].split(
        "function openMobileModal(push)")[0]
    assert "offsetParent" in seg and "visibility" in seg
