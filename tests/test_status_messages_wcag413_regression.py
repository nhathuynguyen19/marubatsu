"""Regression Status Messages WCAG 4.1.3 + Error Identification 3.3.1 (16/12/2026).

Ra source frontend: toast/sync/study/lookup/chatbot/feedback da co
role=status/alert/aria-live dung. Loi that: loi tung truong form auth
(login/register/verify-email) chi chu do hien dong, khong role=alert,
input khong aria-describedby toi loi, JS khong bat/tat aria-invalid;
hop loi chung (errorBox/resendError/errBox/Admin *ErrorBox/profile
*Error) va thong bao trang thai/thanh cong/loading/empty hien dong
khong live region -> trinh doc man hinh khong duoc bao.
Sua semantics toi thieu: role=alert cho loi, role=status cho trang
thai, aria-describedby + aria-invalid dong bo theo setFieldErr.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
FRONTEND = ROOT / "frontend"


def _read(rel):
    return (SRC / rel).read_text(encoding="utf-8")


def _tag(text, el_id):
    m = re.search(r'<\w+\b[^>]*\bid="' + re.escape(el_id) + r'"[^>]*>', text)
    assert m, f"khong thay phan tu #{el_id}"
    return m.group(0)


def _assert_role(text, el_id, role, where):
    tag = _tag(text, el_id)
    assert f'role="{role}"' in tag, (
        f"{where} #{el_id} thieu role={role}: {tag[:180]}")


# (file, [(input_id, error_id), ...])
FIELD_ERRORS = [
    ("content/login/index.html",
     [("email", "emailError"), ("password", "passwordError")]),
    ("content/register/index.html",
     [("username", "usernameError"), ("name", "nameError"),
      ("email", "emailError"), ("password", "passwordError"),
      ("password2", "password2Error"),
      ("consentCheckbox", "consentError")]),
    ("content/verify-email/index.html", [("email", "emailError")]),
]


def test_auth_field_errors_alert_describedby_invalid():
    for rel, pairs in FIELD_ERRORS:
        text = _read(rel)
        for input_id, err_id in pairs:
            _assert_role(text, err_id, "alert", rel)
            tag = _tag(text, input_id)
            assert f'aria-describedby="{err_id}"' in tag, (
                f"{rel} #{input_id} thieu aria-describedby={err_id}: {tag[:180]}")
            assert 'aria-invalid="false"' in tag, (
                f"{rel} #{input_id} thieu aria-invalid ban dau: {tag[:180]}")
        # JS hien/an loi phai bat/tat aria-invalid dung o
        assert "setAttribute('aria-invalid', 'true')" in text, (
            f"{rel}: setFieldErr khong bat aria-invalid")
        assert "setAttribute('aria-invalid', 'false')" in text, (
            f"{rel}: clearFieldErr khong tat aria-invalid")


ALERT_BOXES = {
    "content/login/index.html": ["errorBox", "unverifiedBox"],
    "content/register/index.html": ["errorBox"],
    "content/forgot-password/index.html": ["errorBox", "resendError"],
    "content/reset-password/index.html": ["errorBox"],
    "content/verify-email/index.html": ["errBox"],
    "content/profile/index.html":
        ["displayNameError", "usernameError", "pwError"],
    "content/admin/index.html":
        ["vocabErrorBox", "errorBox", "userAddErrorBox", "grammarErrorBox",
         "grammarAddErrorBox", "foundationAddErrorBox", "feedbackErrorBox",
         "auditErrorBox", "wordEditErrorBox", "wordAddErrorBox",
         "grammarEditErrorBox", "foundationEditErrorBox"],
}

STATUS_BOXES = {
    "content/login/index.html": ["unverifiedResendMsg"],
    "content/register/index.html": ["resendMsg", "verifyWaitMsg"],
    "content/verify-email/index.html": ["resendMsg"],
    "content/profile/index.html":
        ["loadingBox", "resendVerifyMsg", "displayNameOk", "usernameOk",
         "rankingPublicMsg", "pwOk", "sessionMsg"],
    "content/admin/index.html":
        ["loadingBox", "wordEmptyText", "emptyText", "grammarEmptyText",
         "foundationsEmptyText"],
    "content/grammar/index.html": ["grammarLoading", "grammarEmpty"],
    "content/kanji/index.html": ["kanjiEmpty"],
    "content/lookup/index.html": ["lookupLoading"],
    "content/add-words/index.html": ["listLoading", "listEmpty", "listNoMatch"],
    "content/foundations/index.html": ["foundationsEmpty"],
    "content/ranking/index.html": ["rankEmpty"],
}


def test_error_boxes_role_alert():
    for rel, ids in ALERT_BOXES.items():
        text = _read(rel)
        for el_id in ids:
            _assert_role(text, el_id, "alert", rel)


def test_status_boxes_role_status():
    for rel, ids in STATUS_BOXES.items():
        text = _read(rel)
        for el_id in ids:
            _assert_role(text, el_id, "status", rel)


def test_profile_inputs_describedby_error():
    text = _read("content/profile/index.html")
    for input_id, err_id in [("newDisplayName", "displayNameError"),
                             ("newUsername", "usernameError"),
                             ("currentPw", "pwError"),
                             ("newPw", "pwError"),
                             ("newPw2", "pwError")]:
        tag = _tag(text, input_id)
        assert f'aria-describedby="{err_id}"' in tag, (
            f"profile #{input_id} thieu aria-describedby={err_id}: {tag[:180]}")


def test_error_states_with_retry_announce_message():
    # Trang thai loi co nut Thu lai: dong chu loi role=alert (khong boc nut)
    for rel, msg in [
            ("content/grammar/index.html",
             "Không tải được dữ liệu ngữ pháp."),
            ("content/kanji/index.html", "Không tải được dữ liệu Kanji."),
            ("content/lookup/index.html", "Không tải được dữ liệu từ vựng."),
            ("content/add-words/index.html",
             "Không tải được danh sách từ đã lưu.")]:
        text = _read(rel)
        m = re.search(r'<p\b[^>]*role="alert"[^>]*>\s*' + re.escape(msg), text)
        assert m, f"{rel}: dong loi '{msg}' thieu role=alert"


def test_generated_login_carries_fix():
    page = (FRONTEND / "dang-nhap.html").read_text(encoding="utf-8")
    _assert_role(page, "errorBox", "alert", "generated dang-nhap")
    _assert_role(page, "emailError", "alert", "generated dang-nhap")
    assert 'aria-describedby="emailError"' in _tag(page, "email")
