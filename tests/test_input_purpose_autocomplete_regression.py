"""Regression muc dich nhap lieu / autocomplete WCAG 1.3.5 (ra 16/12/2026).

O cua chinh nguoi dung phai co autocomplete dung muc dich (username,
current/new-password, email, name, one-time-code) de trinh duyet/cong
nghe ho tro dien dung. Nguoc lai, form Admin tao tai khoan CHO NGUOI
KHAC, o tim kiem, o noi dung/lý do dong va ma bi mat TOTP phai
autocomplete="off" de trinh duyet khong dien nham thong tin cua chinh
Admin / khong goi y luu mat khau tam vao tai khoan Admin.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
ASSETS = ROOT / "frontend" / "assets"


def _tag(text, element_id):
    m = re.search(r'<input[^>]*\bid="' + re.escape(element_id) + r'"[^>]*>',
                  text)
    assert m, f"khong thay input #{element_id}"
    return m.group(0)


def _src(rel):
    return (SRC / rel).read_text(encoding="utf-8")


def test_own_account_inputs_have_purpose_tokens():
    cases = [
        ("content/login/index.html", "email", "username"),
        ("content/login/index.html", "password", "current-password"),
        ("content/register/index.html", "username", "username"),
        ("content/register/index.html", "name", "name"),
        ("content/register/index.html", "email", "email"),
        ("content/register/index.html", "password", "new-password"),
        ("content/register/index.html", "password2", "new-password"),
        ("content/forgot-password/index.html", "email", "email"),
        ("content/verify-email/index.html", "email", "email"),
        ("content/reset-password/index.html", "password", "new-password"),
        ("content/reset-password/index.html", "password2", "new-password"),
        ("content/profile/index.html", "newDisplayName", "name"),
        ("content/profile/index.html", "newUsername", "username"),
        ("content/profile/index.html", "currentPw", "current-password"),
        ("content/profile/index.html", "newPw", "new-password"),
        ("content/profile/index.html", "newPw2", "new-password"),
        ("content/profile/index.html", "deletePassword", "current-password"),
    ]
    for rel, element_id, token in cases:
        tag = _tag(_src(rel), element_id)
        assert f'autocomplete="{token}"' in tag, (
            f"{rel} #{element_id} phai autocomplete={token}: {tag[:140]}")


def test_admin_create_other_user_no_autofill():
    admin = _src("content/admin/index.html")
    for element_id in ["uName", "uEmail", "uPassword"]:
        tag = _tag(admin, element_id)
        assert 'autocomplete="off"' in tag, (
            f"Admin tao tai khoan nguoi khac #{element_id} phai "
            f'autocomplete="off" tranh dien nham cua Admin: {tag[:140]}')


def test_search_inputs_autocomplete_off():
    cases = [
        ("content/foundations/index.html", "foundationsSearch"),
        ("content/admin/index.html", "feedbackContextIdFilter"),
        ("content/lookup/index.html", "pageSearch"),
        ("content/grammar/index.html", "grammarSearch"),
        ("content/kanji/index.html", "kanjiSearch"),
    ]
    for rel, element_id in cases:
        tag = _tag(_src(rel), element_id)
        assert 'autocomplete="off"' in tag, (
            f"{rel} #{element_id} o tim kiem phai autocomplete=off")


def test_dynamic_content_and_secret_inputs_off():
    manager = (ASSETS / "manager-admin.js").read_text(encoding="utf-8")
    for element_id in ["mgrSecret", "mgrTargetId", "mgrGrantReason"]:
        tag = _tag(manager, element_id)
        assert 'autocomplete="off"' in tag, (
            f"manager-admin.js #{element_id} phai autocomplete=off")
    for marker in ["mgrF-", "mgrComment-"]:
        m = re.search(r'<input[^>]*\bid="' + marker + r'[^>]*>', manager)
        assert m and 'autocomplete="off"' in m.group(0), (
            f"manager-admin.js o dong {marker} phai autocomplete=off")
    # Ma TOTP/recovery cua chinh nguoi dung giu one-time-code.
    for element_id in ["mgrCode", "mgrRecoveryCode", "mgrConfirmCode",
                       "mgrSensitiveCode"]:
        tag = _tag(manager, element_id)
        assert 'autocomplete="one-time-code"' in tag, (
            f"manager-admin.js #{element_id} phai one-time-code")
    ann = (ASSETS / "announcements-admin.js").read_text(encoding="utf-8")
    m = re.search(r'<input[^>]*\bid="annReason-[^>]*>', ann)
    assert m and 'autocomplete="off"' in m.group(0), (
        "announcements-admin.js o ly do phai autocomplete=off")
    chatbot = (ASSETS / "chatbot.js").read_text(encoding="utf-8")
    assert "apiKey.autocomplete = 'off'" in chatbot, (
        "chatbot API key phai autocomplete=off")
