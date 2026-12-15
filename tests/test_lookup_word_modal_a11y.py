"""Tra cứu: modal chi tiết từ có ngữ nghĩa dialog và giữ focus.

Modal đã có Escape, focus nút đóng, trả focus và khóa cuộn, nhưng chưa
role=dialog/aria-modal/aria-labelledby/describedby nên trình đọc màn hình
không biết đây là hộp thoại của từ nào; Tab vẫn thoát ra nền phía sau.
Toast "Đã sao chép" chưa có live region nên không được thông báo.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOOKUP = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend/tra-cuu.html").read_text(encoding="utf-8")


def test_word_modal_dialog_semantics():
    for html in (LOOKUP, GENERATED):
        assert 'id="wordModal" role="dialog" aria-modal="true" ' \
               'aria-labelledby="wordModalWord" aria-describedby="wordModalMeaning"' in html
        assert 'id="copyToast" data-notify-dismissible role="status" aria-live="polite"' in html


def test_word_modal_traps_tab_focus():
    assert "function trapWordModalTab(e)" in LOOKUP
    assert "wordModal.querySelectorAll('a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex=\"-1\"])')" in LOOKUP
    assert "if (e.key === 'Tab' && !wordModal.classList.contains('hidden')) trapWordModalTab(e);" in LOOKUP
    assert "focusable[focusable.length - 1].focus();" in LOOKUP
    assert "focusable[0].focus();" in LOOKUP
