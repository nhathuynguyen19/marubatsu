"""Regression Add-words luu may truoc dong bo sau.

Them/sua khi da dang nhap: ghi outbox localStorage + hien ngay dong
"Chua dong bo" kem nut Gui lai truoc khi backend tra loi; loi thi giu
tren may, mo lai trang/co mang/Gui lai thi gui lai; trung tu da co
trong bai thi mo sua dong cu thay vi them moi.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/add-words/index.html",
    ROOT / "frontend/bo-sung-tu-vung.html",
    ROOT / "frontend/content-only/add-words.html",
]


def test_outbox_local_first_and_retry():
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        assert "marubatsu-custom-words-outbox-" in text, path
        assert "function syncOutbox(manual)" in text, path
        assert "function mergeOutboxIntoList()" in text, path
        assert "Chưa đồng bộ" in text, path
        assert "unsynced-retry" in text, path
        assert "Gửi lại" in text, path
        # Co mang lai thi tu gui lai hang doi.
        assert "window.addEventListener('online'" in text, path
        # Luu may truoc: upsertOutbox truoc syncOutbox trong saveWord.
        assert text.index("upsertOutbox({") < text.rindex("syncOutbox();"), path


def test_duplicate_opens_edit_and_unsynced_delete_local():
    src = FILES[0].read_text(encoding="utf-8")
    # Trung trong bai: mo sua dong cu, khong them moi.
    assert "đã mở sửa dòng cũ bên dưới" in src
    assert "startEdit(dupRow0)" in src
    # Xoa tu tao chua dong bo: chi xoa tren may, khong goi backend.
    assert "if (queuedDel.op === 'create') return;" in src
    # Thoat/tai lai trang khong mat tu chua dong bo (da ghi outbox).
    assert "khong chan roi trang nua" in src
