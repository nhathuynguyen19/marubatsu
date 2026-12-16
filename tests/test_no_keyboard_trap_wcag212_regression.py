"""WCAG 2.1.2 No Keyboard Trap: modal/panel phai thoat duoc bang ban phim
ke ca khi focus roi ra ngoai overlay (click vung trong card, render lai
DOM lam mat phan tu dang focus).

Exact-sequence da tai hien 16/12/2026 (Playwright, du lieu gia): mo modal
dong bo -> Tab toi radio Gop -> ArrowDown chon Khong dung -> renderStep1
thay DOM, focus roi ve BODY -> Escape khong dong (handler chi gan tren
overlay), Shift+Tab di vao trang phia sau backdrop, focus khong nhin thay.
Cung lop loi: beginner guide + review schedule (keydown chi tren overlay),
announcements (Tab trap chi trong panel).

Khoa source + generated: handler Escape/Tab o document co guard trang
thai mo, Tab keo focus tu ngoai vao lai trong modal, chon radio dong bo
giu focus tren radio moi render.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SYNC = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")
GUIDE = (ROOT / "frontend/assets/beginner-guide.js").read_text(encoding="utf-8")
ANN = (ROOT / "frontend/assets/announcements.js").read_text(encoding="utf-8")
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")


def test_sync_modal_escape_tab_document_level_and_radio_focus_kept():
    # Handler o document (khong chi overlay) + guard dang mo: focus o
    # BODY/trang sau van Escape dong duoc, Tab keo vao lai modal.
    assert 'document.addEventListener("keydown", function (e)' in SYNC
    assert "if (!isOpen()) return;" in SYNC
    assert 'overlay.addEventListener("keydown"' not in SYNC
    # Chon radio render lai buoc 1 phai tra focus ve radio vua chon,
    # khong de focus roi ve BODY.
    assert "syncModalRadioDiscard" in SYNC and "syncModalRadioMerge" in SYNC
    click = SYNC.split("label.addEventListener(\"click\"")[1].split("});")[0]
    assert "renderStep1()" in click and ".focus()" in click


def test_beginner_guide_escape_tab_document_level():
    assert 'document.addEventListener("keydown", function (e)' in GUIDE
    assert "if (overlay.hidden) return;" in GUIDE
    assert 'overlay.addEventListener("keydown"' not in GUIDE
    # Tab khi focus ngoai overlay keo vao lai, khong di sau backdrop.
    assert "!overlay.contains(document.activeElement)" in GUIDE


def test_review_schedule_escape_tab_document_level():
    assert 'document.addEventListener("keydown", function (e)' in STUDY
    assert 'rsModal.classList.contains("open")' in STUDY
    assert 'rsModal.addEventListener("keydown"' not in STUDY
    assert "!rsModal.contains(document.activeElement)" in STUDY


def test_announcements_tab_trap_document_level():
    assert "document.addEventListener('keydown', onPanelKeydown)" in ANN
    assert "panel.addEventListener('keydown', onPanelKeydown)" not in ANN
    assert "!panel.contains(document.activeElement)" in ANN


def test_generated_assets_carry_fix():
    for name, marker in (("sync-modal", "if (!isOpen()) return;"),
                         ("beginner-guide", "if (overlay.hidden) return;"),
                         ("announcements", "onPanelKeydown")):
        gen = list((ROOT / "frontend/assets").glob(f"{name}.*.js"))
        assert gen, f"thieu generated {name} hash"
        assert any(marker in p.read_text(encoding="utf-8") for p in gen), name
    study_gen = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    assert "!rsModal.contains(document.activeElement)" in study_gen
