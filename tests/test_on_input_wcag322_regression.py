"""WCAG 3.2.2 On Input: doi vai tro/khoa tai khoan Admin phai xac nhan.

Bug: select vai tro user/admin o tab Tai khoan Admin ban 'change' la goi
ngay adminSetRole (phim mui ten tren select co the cap quyen admin tuc
thi), nut Khoa tai khoan 1 cham goi ngay adminSetActivated(false), ca hai
khong xac nhan; renderRows() sau do lam focus roi ve BODY.
Sua: confirm truoc khi goi API (Huy thi select tro ve vai tro cu, khong
goi API), Mo lai khong can confirm, tra focus ve dung control sau render.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")


def _seg(start_marker, length=1400):
    start = ADMIN.index(start_marker)
    return ADMIN[start:start + length]


def test_role_change_confirms_before_api():
    seg = _seg("$('usersBody').addEventListener('change'")
    assert "window.confirm" in seg
    assert seg.index("window.confirm") < seg.index("A.adminSetRole")
    # Huy: select tro ve vai tro cu, khong goi API.
    assert "el.value = u.role" in seg


def test_lock_account_confirms_before_api_unlock_does_not():
    seg = _seg("var next = u.is_activated === false ? true : false;")
    assert "window.confirm" in seg
    assert seg.index("window.confirm") < seg.index("A.adminSetActivated")
    # Chi khoa (next === false) moi confirm; mo lai di thang.
    assert "if (!next && !window.confirm" in seg


def test_focus_restored_after_render_rows():
    # Helper tra focus ve dung control cua tai khoan sau khi render lai.
    assert "function refocusUserControl" in ADMIN
    seg = _seg("$('usersBody').addEventListener('change'")
    assert "refocusUserControl(id, 'role')" in seg
    seg2 = _seg("var next = u.is_activated === false ? true : false;")
    assert "refocusUserControl(id, 'activated')" in seg2


def test_confirm_text_names_account_and_roles():
    seg = _seg("$('usersBody').addEventListener('change'")
    assert "Đổi vai trò" in seg
    seg2 = _seg("var next = u.is_activated === false ? true : false;")
    assert "Khóa tài khoản" in seg2
