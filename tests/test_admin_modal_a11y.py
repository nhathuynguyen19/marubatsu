"""Admin: sáu modal có ngữ nghĩa dialog và giữ focus an toàn.

Modal xác nhận từng focus thẳng nút Xóa/Xác nhận, Tab thoát ra nền,
Escape chỉ có ở một modal, đóng không trả focus/khóa cuộn. Bốn modal
sửa/thêm chưa có role=dialog/aria-modal/labelledby và mở không đưa
focus vào trường đầu tiên.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend/quan-tri.html").read_text(encoding="utf-8")


def test_admin_modals_dialog_semantics():
    for html in (ADMIN, GENERATED):
        assert 'id="adminConfirmTitle"' in html
        assert (
            'role="alertdialog" aria-modal="true" '
            'aria-labelledby="adminConfirmTitle" '
            'aria-describedby="adminConfirmText"' in html
        )
        for modal, title in (
            ("wordModal", "wordModalTitle"),
            ("wordAddModal", "wordAddModalTitle"),
            ("grammarEditModal", "grammarEditModalTitle"),
            ("foundationEditModal", "foundationEditModalTitle"),
        ):
            assert f'id="{modal}"' in html
            assert f'id="{title}"' in html
            assert (
                'role="dialog" aria-modal="true" '
                f'aria-labelledby="{title}"' in html
            )


def test_admin_modals_focus_trap_return_scroll_lock_and_escape():
    assert "function openAdminModal(modalId, initialFocusSelector)" in ADMIN
    assert "function closeAdminModal(modalId)" in ADMIN
    assert "function trapAdminModalTab(e)" in ADMIN
    assert "returnFocus: document.activeElement" in ADMIN
    assert "document.body.style.overflow = 'hidden';" in ADMIN
    assert "back.focus();" in ADMIN
    # Focus đầu an toàn: Hủy cho xác nhận, trường đầu cho form sửa/thêm.
    assert "openAdminModal('adminConfirmModal', '#adminConfirmCancelBtn');" in ADMIN
    assert "openAdminModal('promptConfirmModal', '#promptConfirmCancelBtn');" in ADMIN
    assert "openAdminModal('wordModal', '#editWritten');" in ADMIN
    assert "openAdminModal('wordAddModal', '#addWritten');" in ADMIN
    assert "openAdminModal('grammarEditModal', '#editGTitle');" in ADMIN
    assert "openAdminModal('foundationEditModal', '#editFTopic');" in ADMIN
    assert "$('adminConfirmOkBtn').focus();" not in ADMIN
    assert "$('promptConfirmOkBtn').focus();" not in ADMIN
    # Escape đóng modal trên cùng đúng luồng hủy/đóng.
    assert "function closeTopAdminModalWithEscape()" in ADMIN
