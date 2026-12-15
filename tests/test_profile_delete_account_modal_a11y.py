"""Profile: modal xóa tài khoản giữ focus và báo lỗi truy cập được.

Modal hai bước từng mở mà không đưa focus vào lựa chọn an toàn, Tab
thoát ra nền, đóng không trả focus/khóa cuộn, lỗi mật khẩu không có
live region và ô mật khẩu 14px có thể khiến iOS Safari tự zoom.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = (ROOT / "frontend/src/content/profile/index.html").read_text(
    encoding="utf-8"
)
GENERATED = [
    (ROOT / "frontend/ho-so.html").read_text(encoding="utf-8"),
    (ROOT / "frontend/content-only/profile.html").read_text(encoding="utf-8"),
]


def test_delete_account_dialog_semantics_and_mobile_controls():
    for html in (PROFILE, *GENERATED):
        assert 'id="deleteDialog"' in html
        assert (
            'role="alertdialog" aria-modal="true" '
            'aria-labelledby="deleteModalTitle" '
            'aria-describedby="deleteStep1Desc"' in html
        )
        assert 'id="deleteStep1Desc"' in html
        assert 'id="deleteStep2Desc"' in html
        assert 'id="deleteModalClose"' in html
        assert "width:44px;height:44px;flex:0 0 44px" in html
        assert 'id="deletePassword"' in html
        assert 'aria-describedby="deleteError"' in html
        assert 'aria-invalid="false"' in html
        assert "text-base md:text-sm" in html
        assert (
            'id="deleteError" role="alert" aria-live="assertive"' in html
        )


def test_delete_account_focus_trap_return_scroll_lock_and_error_state():
    assert "var deleteReturnFocus = null;" in PROFILE
    assert "var deletePreviousOverflow = '';" in PROFILE
    assert "function trapDeleteModalTab(e)" in PROFILE
    assert "deleteReturnFocus = document.activeElement;" in PROFILE
    assert "document.body.style.overflow = 'hidden';" in PROFILE
    assert "document.getElementById('deleteLaterBtn').focus();" in PROFILE
    assert "deleteReturnFocus.focus();" in PROFILE
    assert "document.body.style.overflow = deletePreviousOverflow;" in PROFILE
    assert "delDialog.setAttribute('aria-describedby', 'deleteStep2Desc');" in PROFILE
    assert "delDialog.setAttribute('aria-describedby', 'deleteStep1Desc');" in PROFILE
    assert "delPw.setAttribute('aria-invalid', 'true');" in PROFILE
    assert "delPw.setAttribute('aria-invalid', 'false');" in PROFILE
    assert "if (delConfirm.disabled) return;" in PROFILE
