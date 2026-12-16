"""Regression Labels or Instructions WCAG 3.3.2 (ra 16/12/2026).

Huong dan dinh dang/gioi han phai con thay duoc khi dang go va gan voi o
nhap cho trinh doc man hinh, khong chi nam trong placeholder (go vao la
mat) hoac maxlength cat im lang. Loi that: mat khau moi o Dang ky/Dat lai/
Ho so chi ghi "It nhat 8 ky tu" trong placeholder; hint ten dang nhap
Dang ky co chu nhung chua aria-describedby; ten hien thi/ten dang nhap
Ho so va ten/ghi chu prompt Admin co maxlength khong bao gioi han.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"


def _read(rel):
    return (SRC / rel).read_text(encoding="utf-8")


def _tag(text, element_id):
    m = re.search(r'<(?:input|textarea)\b[^>]*id="' + element_id + r'"[^>]*>', text)
    assert m, f"khong thay o #{element_id}"
    return m.group(0)


def _describedby(tag):
    m = re.search(r'aria-describedby="([^"]*)"', tag)
    return m.group(1).split() if m else []


def _hint_text(text, hint_id):
    m = re.search(r'id="' + hint_id + r'"[^>]*>(.*?)</p>', text, re.S)
    assert m, f"khong thay hint #{hint_id}"
    return re.sub(r"<[^>]+>", "", m.group(1))


def _assert_hint(text, element_id, hint_id, needle):
    tag = _tag(text, element_id)
    assert hint_id in _describedby(tag), (
        f"#{element_id} phai aria-describedby toi #{hint_id} "
        f"(tag={tag!r})")
    assert needle in _hint_text(text, hint_id), (
        f"hint #{hint_id} phai neu ro {needle!r}")


def test_register_username_and_password_hints():
    page = _read("content/register/index.html")
    _assert_hint(page, "username", "usernameHint", "3–30 ký tự")
    _assert_hint(page, "password", "passwordHint", "Ít nhất 8 ký tự")
    assert 'minlength="8"' in _tag(page, "password")


def test_reset_password_hint():
    page = _read("content/reset-password/index.html")
    _assert_hint(page, "password", "passwordHint", "Ít nhất 8 ký tự")
    assert 'minlength="8"' in _tag(page, "password")


def test_profile_hints():
    page = _read("content/profile/index.html")
    _assert_hint(page, "newDisplayName", "displayNameHint", "100 ký tự")
    _assert_hint(page, "newUsername", "usernameHint", "3–30 ký tự")
    _assert_hint(page, "newPw", "newPwHint", "Ít nhất 8 ký tự")
    assert 'minlength="8"' in _tag(page, "newPw")


def test_admin_prompt_label_note_limits():
    page = _read("content/admin/index.html")
    _assert_hint(page, "promptLabel", "promptLabelHint", "120 ký tự")
    _assert_hint(page, "promptNote", "promptNoteHint", "500 ký tự")
