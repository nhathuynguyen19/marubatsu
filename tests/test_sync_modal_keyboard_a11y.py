"""Modal dong bo 2 buoc: Escape/Tab trap/khoa cuon/describedby/44px.

Exact-sequence khoa o QA Playwright; test nay khoa source + generated
de cac duong ban phim khong bi mat khi sua sync sau nay.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SYNC = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")


def test_escape_tab_trap_and_scroll_lock():
    assert "function trapSyncModalTab(e)" in SYNC
    # WCAG 2.1.2 (16/12): handler o document + guard isOpen, focus roi
    # ra BODY van Escape/Tab duoc (khong chi gan tren overlay).
    assert 'document.addEventListener("keydown", function (e)' in SYNC
    assert "if (!isOpen()) return;" in SYNC
    assert 'e.key === "Escape"' in SYNC
    assert 'closeChoices("later")' in SYNC
    assert 'e.key === "Tab"' in SYNC
    assert "trapSyncModalTab(e)" in SYNC
    # Khoa cuon nen khi mo, mo khoa dung gia tri cu khi dong.
    assert "modalPrevBodyOverflow" in SYNC
    assert 'document.body.style.overflow = "hidden"' in SYNC
    assert "document.body.style.overflow = modalPrevBodyOverflow" in SYNC
    # Busy (dang gui) khong Escape dong giua chung.
    assert "modalBusy" in SYNC


def test_describedby_per_step_and_touch_targets():
    # describedby gan khi render buoc (phan tu dich da co), khong treo luc an.
    assert 'm.overlay.setAttribute("aria-describedby", "syncModalDesc")' in SYNC
    # Mo ta buoc 1 + buoc 2 gop + canh bao loai bo deu la describedby.
    assert SYNC.count('desc.id = "syncModalDesc"') >= 2
    assert 'danger.id = "syncModalDanger"' in SYNC
    assert 'setAttribute("aria-describedby", "syncModalDanger")' in SYNC
    # Nut link De sau/Dang xuat >= 44px. Nut Thu lai toast la vien
    # thuoc nho 28px, vung cham mo rong vo hinh ::after -8px tren/duoi
    # thanh 44px; X 44x44 o notify-dismiss.js.
    assert "#syncModalCard .sm-link{display:block;width:100%" in SYNC
    assert "min-height:44px" in SYNC.split("#syncModalCard .sm-link")[1].split("}")[0]
    retry = SYNC.split("#syncToast button:not(.mb-notify-x){")[1].split("}")[0]
    assert "height:28px" in retry and "white-space:nowrap" in retry
    assert "#syncToast button:not(.mb-notify-x)::after" in SYNC
    assert "inset:-8px -4px" in SYNC.split("#syncToast button:not(.mb-notify-x)::after")[1].split("}")[0]
    assert "min-height:28px" in SYNC.split("#syncToast .mb-notify-action")[1].split("}")[0]
    notify = (ROOT / "frontend/assets/notify-dismiss.js").read_text(encoding="utf-8")
    assert ".mb-notify-action::after" in notify and "top:-8px" in notify
    assert "width:44px" in notify and "height:44px" in notify
    # Generated hash file cung chua ban sua (rebuild dung thu tu).
    gen = list((ROOT / "frontend/assets").glob("sync-modal.*.js"))
    assert gen, "thieu generated sync-modal hash"
    assert any("trapSyncModalTab" in p.read_text(encoding="utf-8") for p in gen)
