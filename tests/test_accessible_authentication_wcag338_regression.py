"""WCAG 3.3.8 Accessible Authentication + 3.3.7 Redundant Entry.

Dang nhap khong duoc bat nguoi dung giai do nhan thuc / go lai ky tu /
nho mat khau ma khong co co che ho tro: phai dan (paste) duoc, trinh
quan ly mat khau autofill duoc (autocomplete dung), captcha tu giai
khong do, ma TOTP autocomplete one-time-code. Thong tin da nhap trong
cung quy trinh (email gui lai xac minh/quen mat khau, dien san dang
nhap sau xac minh) khong bat nhap lai. Khoa chong troi.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HASHED = re.compile(r"\.[0-9a-f]{10,}\.js$")


def _sources():
    for p in (ROOT / "frontend/src").rglob("*"):
        if p.suffix in {".html", ".js"}:
            yield p
    for p in (ROOT / "frontend/assets").glob("*.js"):
        if HASHED.search(p.name) or ".min." in p.name:
            continue
        yield p


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_no_paste_blocking_and_contextmenu_only_on_study_card():
    # Dan mat khau/ma xac thuc tu trinh quan ly mat khau khong bi chan o dau.
    # contextmenu chi duoc chan tren mat the Hoc (giu xem nhanh, tranh
    # menu hien khi giu lau), khong chan o form xac thuc.
    paste_offenders, menu_offenders = [], []
    for p in _sources():
        text = p.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"onpaste|addEventListener\(['\"]paste['\"]", text):
            paste_offenders.append(str(p.relative_to(ROOT)))
        if re.search(r"addEventListener\(['\"]contextmenu['\"]", text):
            menu_offenders.append(str(p.relative_to(ROOT)))
    assert paste_offenders == []
    assert menu_offenders == ["frontend/src/content/study/index.html"]


def test_auth_autocomplete_supports_password_managers():
    login = _read("frontend/src/content/login/index.html")
    assert 'id="email" name="email" type="text" autocomplete="username"' in login
    assert 'id="password" name="password" type="password" autocomplete="current-password"' in login
    register = _read("frontend/src/content/register/index.html")
    assert 'autocomplete="email"' in register
    assert register.count('autocomplete="new-password"') == 2
    assert 'autocomplete="email"' in _read("frontend/src/content/forgot-password/index.html")
    assert _read("frontend/src/content/reset-password/index.html").count('autocomplete="new-password"') == 2
    profile = _read("frontend/src/content/profile/index.html")
    assert 'id="currentPw" type="password" autocomplete="current-password"' in profile
    assert profile.count('autocomplete="new-password"') == 2


def test_captcha_is_proof_of_work_not_cognitive_puzzle():
    for rel in ("frontend/src/content/login/index.html",
                "frontend/src/content/register/index.html"):
        text = _read(rel)
        assert '<altcha-widget id="altchaWidget" hidefooter auto="onload">' in text
    # Khong captcha go lai ky tu / chon hinh o bat ky dau khac
    offenders = [str(p.relative_to(ROOT)) for p in _sources()
                 if re.search(r"recaptcha|hcaptcha|turnstile", p.read_text(encoding="utf-8", errors="ignore"), re.I)]
    assert offenders == []


def test_totp_inputs_allow_one_time_code_autofill():
    mgr = _read("frontend/assets/manager-admin.js")
    for field in ("mgrCode", "mgrRecoveryCode", "mgrConfirmCode", "mgrSensitiveCode"):
        assert re.search(r'id=\\?"' + field + r'\\?"[^>]*autocomplete=\\?"one-time-code', mgr), field


def test_no_redundant_entry_in_auth_flows():
    register = _read("frontend/src/content/register/index.html")
    # Gui lai xac minh dung email da nhap, khong hoi lai
    assert "resendVerification(email)" in register
    # Xac minh xong dien san dang nhap
    assert "marubatsu-login-prefill" in register
    login = _read("frontend/src/content/login/index.html")
    assert "marubatsu-login-prefill" in login
    forgot = _read("frontend/src/content/forgot-password/index.html")
    assert "forgotPassword(sentEmail)" in forgot
    # Modal Gop y khong hoi lai email/ten
    feedback = _read("frontend/src/partials/feedback-modal.html")
    assert 'type="email"' not in feedback
