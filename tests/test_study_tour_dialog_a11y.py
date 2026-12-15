"""Dialog huong dan hoc 9 buoc: giu focus, tra focus, bao doi buoc (a11y)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend/content-only/study.html").read_text(encoding="utf-8")


def test_tour_dialog_semantics_and_live_region():
    for html in [STUDY, GENERATED]:
        assert 'id="studyTourOverlay" role="dialog" aria-modal="true" ' \
               'aria-labelledby="studyTourTitle" ' \
               'aria-describedby="studyTourStepLabel studyTourBody"' in html
        assert 'id="studyTourLive" class="sr-only-label" role="status" aria-live="polite"' in html
    # Doi buoc phai thong bao cho trinh doc man hinh (focus van o nut).
    assert '$("studyTourLive").textContent = "Bước " + (tourStep + 1) + "/" +' in STUDY


def test_tour_dialog_focus_trap_and_return_focus():
    assert "var tourReturnFocus = null;" in STUDY
    assert "function tourFocusableButtons()" in STUDY
    assert 'e.key === "Tab"' in STUDY
    assert "tourReturnFocus.focus();" in STUDY
    # Quay ve buoc 1 lam nut Quay lai disabled: focus khong duoc roi ve body.
    assert 'document.activeElement === $("studyTourBack")' in STUDY
    # Cuon chuot tren overlay khong cuon trang sau lung (van scrollIntoView duoc).
    assert 'addEventListener("wheel"' in STUDY


def test_tour_buttons_touch_targets_44px():
    assert "#studyTourSkip { font-size: 13px; font-weight: 600; color: #6B7280; " \
           "padding: 8px 10px; min-height: 44px; }" in STUDY
    assert "#studyTourBack, #studyTourNext { border-radius: 10px; padding: 8px 14px;\n" \
           "    font-size: 13px; font-weight: 700; min-height: 44px; }" in STUDY
    assert "padding: 7px 13px; font-size: 13px; font-weight: 700; white-space: nowrap;\n" \
           "    min-height: 44px;" in STUDY
