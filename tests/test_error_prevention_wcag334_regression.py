"""WCAG 3.3.4 Error Prevention (Data): xoa anh dai dien phai xac nhan truoc.

Bug: #avatarDeleteBtn 1 cham goi ngay DELETE /auth/me/avatar, khong xac
nhan, khong hoan tac, khong thong bao aria-live. Sua: modal alertdialog
theo mau san co; chi nut xac nhan moi DELETE; Huy/Escape/backdrop khong
xoa; focus vao Huy, dong tra focus ve nut mo; ket qua aria-live.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = (ROOT / "frontend/src/content/profile/index.html").read_text(encoding="utf-8")


def test_avatar_delete_has_confirm_alertdialog():
    assert 'id="avatarDeleteModal"' in PROFILE
    assert 'role="alertdialog"' in PROFILE
    assert 'aria-labelledby="avatarDeleteTitle"' in PROFILE
    assert 'id="avatarDeleteConfirmBtn"' in PROFILE
    assert 'id="avatarDeleteCancelBtn"' in PROFILE


def test_delete_button_only_opens_modal_not_delete():
    # Handler nut Xoa anh chi mo modal, khong goi DELETE truc tiep.
    start = PROFILE.index("if (delBtn) delBtn.addEventListener('click'")
    handler = PROFILE[start:start + 300]
    assert "openAvatarDeleteModal" in handler
    assert "method: 'DELETE'" not in handler


def test_only_confirm_calls_delete_once():
    assert PROFILE.count("api('/auth/me/avatar', { method: 'DELETE' })") == 1
    start = PROFILE.index("avatarDeleteConfirmBtn")
    # DELETE nam sau handler xac nhan, khong nam o handler nut mo.
    assert PROFILE.index("method: 'DELETE'") > PROFILE.index(
        "getElementById('avatarDeleteConfirmBtn')")


def test_cancel_escape_backdrop_and_focus_return():
    assert "avatarDeleteCancelBtn" in PROFILE
    seg = PROFILE[PROFILE.index("avatarModalKeydown"):]
    assert "'Escape'" in seg[:600]
    assert "closeAvatarDeleteModal" in PROFILE
    # Focus vao Huy khi mo, tra ve nut mo khi dong.
    assert "cancelBtn.focus()" in PROFILE
    assert "delBtn.focus()" in PROFILE


def test_result_announced_aria_live():
    assert 'id="avatarStatus"' in PROFILE
    assert 'aria-live="polite"' in PROFILE
    assert "Đã xóa ảnh đại diện." in PROFILE
