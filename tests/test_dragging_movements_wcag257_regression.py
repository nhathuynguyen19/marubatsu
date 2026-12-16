"""WCAG 2.5.7 Dragging Movements.

Moi thao tac keo phai co duong bam mot cham thay the, tru keo thiet yeu
(ve net). Pull-to-refresh truoc day chi keo xuong moi tai lai duoc; PWA
standalone khong co nut reload cua trinh duyet nen nguoi khong keo duoc
khong co duong tai lai trang. Footer phai co nut "Tai lai trang" mot cham
dung chung guard dong bo cua pull-refresh.
Cac keo khac da co thay the: chuong (nut x/backdrop/Escape), chatbot
sheet (x/Escape/Enter tay nam), suggestion (nut >), tay nam cot (bam
track + ban phim slider), the hoc (bam lat).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOOTER = (ROOT / "frontend/src/partials/footer.html").read_text(encoding="utf-8")
PULL = (ROOT / "frontend/assets/pull-refresh.js").read_text(encoding="utf-8")
ANN = (ROOT / "frontend/assets/announcements.js").read_text(encoding="utf-8")
CHAT = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")
ADD = (ROOT / "frontend/src/content/add-words/index.html").read_text(encoding="utf-8")


def test_footer_has_one_tap_reload_button():
    assert 'id="footerReloadBtn"' in FOOTER
    assert "Tải lại trang" in FOOTER
    assert '<button id="footerReloadBtn" type="button"' in FOOTER


def test_reload_button_uses_sync_guard_not_raw_reload():
    # Nut footer goi startReload (hoan khi dang dong bo), khong reload thang.
    assert "footerReloadBtn" in PULL
    assert "startReload" in PULL.split("footerReloadBtn")[1][:400]
    assert "reload: startReload" in PULL


def test_other_drags_have_single_pointer_alternatives():
    assert "closeBtn.addEventListener('click', closePanel)" in ANN
    assert "backdrop.addEventListener('click', closePanel)" in ANN
    assert "next.addEventListener('click'" in CHAT  # suggestion >
    assert "els.sheetHandle.addEventListener('keydown'" in CHAT
    assert "colTrack.addEventListener('click'" in ADD  # bam track cot
