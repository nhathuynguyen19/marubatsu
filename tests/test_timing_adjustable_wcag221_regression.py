"""WCAG 2.2.1 Timing Adjustable + 2.2.2 Pause/Stop/Hide: thong bao tu
an (toast 1,4-12 giay) phai tam dung dem nguoc khi nguoi dung re chuot
hoac Tab focus vao thong bao (vd nut Thu lai/X), roi tiep tuc dem phan
con lai khi roi di. Ra 16/12/2026: layout toast 4s, sync toast 5s/loi
12s kem Thu lai, copy toast 1,4-1,6s, load notice 4s, pill offline 6s
deu setTimeout an thang, khong pause hover/focus -> nguoi dung ban phim
chua kip toi nut Thu lai thi thong bao da bien mat.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


NOTIFY = read("frontend/assets/notify-dismiss.js")
LAYOUT = read("frontend/assets/layout.js")
SYNC = read("frontend/assets/sync-modal.js")
KANJI = read("frontend/assets/kanji-modal.js")
SW = read("frontend/assets/sw-register.js")
STUDY = read("frontend/src/content/study/index.html")
LOOKUP = read("frontend/src/content/lookup/index.html")


def test_notify_helper_pauses_on_hover_and_focus():
    seg = NOTIFY.split("function autoHide")[1].split("function kindFor")[0]
    assert "mouseenter" in seg and "mouseleave" in seg
    assert "focusin" in seg and "focusout" in seg
    # Dem phan con lai, khong dem lai tu dau sau moi lan pause.
    assert "remaining" in seg
    assert "autoHide: autoHide" in NOTIFY
    assert "cancelAutoHide: cancelAutoHide" in NOTIFY


def test_layout_and_sync_toasts_use_pausable_auto_hide():
    assert "MarubatsuNotify.autoHide(t, 4000" in LAYOUT
    assert "opts.error ? 12000 : 5000" in SYNC
    assert "MarubatsuNotify.autoHide(m.toast" in SYNC


def test_copy_toasts_and_load_notice_use_pausable_auto_hide():
    assert "MarubatsuNotify.autoHide(toast, 1400" in KANJI
    assert "MarubatsuNotify.autoHide(toast, 1400" in LOOKUP
    assert "MarubatsuNotify.autoHide(t, 1600" in STUDY
    assert "MarubatsuNotify.autoHide(n.box, 4000" in STUDY


def test_offline_pill_uses_pausable_auto_hide():
    assert "MarubatsuNotify.autoHide(pill, autoHideMs" in SW
