"""Ghi chép: ba modal quyết định có ngữ nghĩa dialog và giữ focus.

Modal xóa/trùng/lỗi lưu đã có Escape và bấm nền, nhưng chưa
role=dialog/alertdialog, aria-modal/labelledby/describedby; mở modal
không đưa focus vào lựa chọn an toàn, Tab thoát ra nền, đóng không trả
focus và nền vẫn cuộn. Người dùng bàn phím/trình đọc màn hình có thể
mất vị trí hoặc kích hoạt nhầm hành động phá hủy.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADD_WORDS = (ROOT / "frontend/src/content/add-words/index.html").read_text(
    encoding="utf-8"
)
GENERATED = (ROOT / "frontend/bo-sung-tu-vung.html").read_text(encoding="utf-8")


def test_add_words_modals_dialog_semantics():
    for html in (ADD_WORDS, GENERATED):
        assert (
            'id="deleteModal" role="alertdialog" aria-modal="true" '
            'aria-labelledby="deleteModalTitle" '
            'aria-describedby="deleteWordLabel"' in html
        )
        assert (
            'id="dupModal" role="dialog" aria-modal="true" '
            'aria-labelledby="dupModalTitle" '
            'aria-describedby="dupModalDesc"' in html
        )
        assert 'id="dupModalTitle"' in html
        assert 'id="dupModalDesc"' in html
        assert (
            'id="saveErrorModal" role="alertdialog" aria-modal="true" '
            'aria-labelledby="saveErrorTitle" '
            'aria-describedby="saveErrorWord saveErrorCause"' in html
        )
        assert 'id="saveErrorTitle"' in html


def test_add_words_modals_focus_trap_return_and_scroll_lock():
    assert "function openAddWordsModal(modal, initialFocusId)" in ADD_WORDS
    assert "function closeAddWordsModal(modal, restoreFocus)" in ADD_WORDS
    assert "function trapAddWordsModalTab(e)" in ADD_WORDS
    assert "modal.querySelectorAll('a[href], button:not([disabled]), " \
           "input:not([disabled]), select:not([disabled]), " \
           "textarea:not([disabled]), [tabindex]:not([tabindex=\"-1\"])')" in ADD_WORDS
    assert "document.body.style.overflow = 'hidden';" in ADD_WORDS
    assert "back.focus();" in ADD_WORDS
    # Focus đầu là lựa chọn an toàn, không phải nút xóa/thay thế.
    assert "openAddWordsModal(deleteModal, 'deleteCancel');" in ADD_WORDS
    assert "openAddWordsModal(dupModal, 'dupKeep');" in ADD_WORDS
    assert "openAddWordsModal(saveErrorModal, 'saveErrorEdit');" in ADD_WORDS
