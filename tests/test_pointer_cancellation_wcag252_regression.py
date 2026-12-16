"""WCAG 2.5.2 Pointer Cancellation: keo bottom sheet chatbot / panel
chuong qua nguong dong roi bi trinh duyet huy pointer (pointercancel:
cuon gianh cu chi, cham thu hai, thong bao he thong) thi panel phai
khoi phuc va o lai, khong dong nhu nguoi dung tha tay chu dich
(pointerup). Ra 16/12/2026: ca hai dung chung handler end cho up/cancel
nen cancel sau khi keo >110px (chatbot) / >80px (chuong) van dong.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


CHATBOT = read("frontend/assets/chatbot.js")
ANN = read("frontend/assets/announcements.js")
PULL = read("frontend/assets/pull-refresh.js")
STUDY = read("frontend/src/content/study/index.html")


def test_chatbot_sheet_cancel_aborts_instead_of_closing():
    seg = CHATBOT.split("function wireSheetDrag()")[1].split(
        "function placePanel()")[0]
    # Handler phan biet huy voi tha tay, cancel khong requestCloseChat.
    assert "cancelled" in seg
    assert "pointercancel" in seg
    cancel_part = seg.split("addEventListener('pointercancel'")[1]
    assert "true" in cancel_part.split("});")[0]
    # Dieu kien dong chi khi khong bi huy.
    assert "!cancelled" in seg


def test_announcements_panel_cancel_aborts_instead_of_closing():
    seg = ANN.split("function bindDrag(handle)")[1].split(
        "function onPanelKeydown")[0]
    assert "cancelled" in seg
    assert "pointercancel" in seg
    cancel_part = seg.split("addEventListener('pointercancel'")[1]
    assert "true" in cancel_part.split(");")[0]
    assert "!cancelled" in seg


def test_pull_refresh_cancel_never_reloads():
    # Dung san, khoa lai de khong hoi quy: cancel khong startReload.
    assert "finishDrag(e, true)" in PULL
    assert "if (!cancelled && claimed && pullPx >= THRESHOLD)" in PULL


def test_study_card_cancel_never_flips():
    # Dung san: pointercancel huy peek, khong lat the.
    assert 'face.addEventListener("pointercancel", cancelPress)' in STUDY
