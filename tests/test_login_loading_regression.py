"""Regression nut Dang nhap dang tai (PR #255).

Chay script inline that cua trang dang nhap trong node + DOM mock:
submit lap chi goi login 1 lan, nut disabled + aria-busy + spinner +
giu minWidth, loi thi dung spinner/bat lai nut/hien loi/reset CAPTCHA,
thanh cong chuyen trang. Reduced-motion tat animation spinner.
Truoc day submit lap tao 2 request va nut chi doi chu.
"""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOGIN_SRC = ROOT / "frontend/src/content/login/index.html"
LOGIN_BUILT = ROOT / "frontend/dang-nhap.html"

HARNESS = r"""
const fs = require("fs");
class El {
  constructor(id) {
    this.id = id || ""; this.value = ""; this.textContent = "";
    this.innerHTML = ""; this.disabled = false; this.style = {};
    this.attrs = {}; this.handlers = {}; this.dataset = {};
    this.offsetWidth = 320; this.type = "password";
    const self = this; this._cls = new Set(["hidden"]);
    this.classList = {
      add: (...c) => c.forEach(x => self._cls.add(x)),
      remove: (...c) => c.forEach(x => self._cls.delete(x)),
      contains: c => self._cls.has(c),
      toggle: (c, on) => { on ? self._cls.add(c) : self._cls.delete(c); },
    };
  }
  setAttribute(k, v) { this.attrs[k] = v; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(n, f) { (this.handlers[n] = this.handlers[n] || []).push(f); }
  appendChild(c) { if (c.id) els[c.id] = c; return c; }
}
const els = {};
["loginForm", "errorBox", "submitBtn", "email", "password",
 "togglePassword", "eyeOpen", "eyeClosed", "altchaWidget",
 "emailError", "passwordError", "unverifiedBox"].forEach(id => {
  els[id] = new El(id);
});
els.email.value = "ban@example.com";
els.password.value = "secret";
els.submitBtn.textContent = "Đăng nhập";
let domReady = null;
global.window = global;
window.location = { search: "", href: "" };
global.sessionStorage = { getItem: () => null, removeItem: () => {} };
global.document = {
  head: new El("head"),
  getElementById: id => els[id] || null,
  createElement: tag => new El(""),
  addEventListener: (n, f) => { if (n === "DOMContentLoaded") domReady = f; },
};
let loginCalls = 0, resetCalls = 0, deferred = null;
window.MarubatsuAuth = {
  captchaValue: () => "captcha-ok",
  captchaChallengeUrl: () => "/auth/captcha-challenge",
  isSecureContext: () => true,
  resetCaptcha: () => { resetCalls += 1; },
  login: () => {
    loginCalls += 1;
    return new Promise((res, rej) => { deferred = { res, rej }; });
  },
};
const html = fs.readFileSync(process.argv[2], "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)]
  .map(m => m[1]).filter(s => s.includes("loginForm"));
if (!scripts.length) throw new Error("khong thay script dang nhap");
eval(scripts[scripts.length - 1]);
domReady();
const submit = () => els.loginForm.handlers.submit.forEach(
  f => f({ preventDefault: () => {} }));
const tick = () => new Promise(r => setTimeout(r, 20));
(async () => {
  const r = {};
  submit(); submit();  // bam lap trong luc dang tai
  r.callsWhileLoading = loginCalls;
  r.loading = {
    disabled: els.submitBtn.disabled,
    busy: els.submitBtn.getAttribute("aria-busy"),
    minWidth: els.submitBtn.style.minWidth,
    spinner: els.submitBtn.innerHTML.includes("login-spinner"),
    label: els.submitBtn.innerHTML.includes("Đang đăng nhập…"),
  };
  r.spinCss = els.loginSpinStyle ? els.loginSpinStyle.textContent : "";
  deferred.rej(new Error("Sai thong tin dang nhap."));
  await tick();
  r.afterError = {
    disabled: els.submitBtn.disabled,
    busy: els.submitBtn.getAttribute("aria-busy"),
    minWidth: els.submitBtn.style.minWidth,
    text: els.submitBtn.textContent,
    error: els.errorBox.textContent,
    errorShown: !els.errorBox.classList.contains("hidden"),
    resetCalls,
  };
  submit();
  r.callsSecondTry = loginCalls;
  deferred.res({});
  await tick();
  r.hrefAfterSuccess = window.location.href;
  r.restoredAfterSuccess = !els.submitBtn.disabled &&
    els.submitBtn.textContent === "Đăng nhập";
  console.log(JSON.stringify(r));
})().catch(e => { console.error(e); process.exit(1); });
"""


def _run():
    node = shutil.which("node")
    if not node:
        pytest.skip("node khong co")
    with tempfile.NamedTemporaryFile(
            "w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(HARNESS)
        harness = f.name
    try:
        out = subprocess.run([node, harness, str(LOGIN_SRC)],
                             capture_output=True, text=True, timeout=30)
    finally:
        Path(harness).unlink(missing_ok=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_submit_lap_chi_mot_request_va_trang_thai_tai():
    r = _run()
    assert r["callsWhileLoading"] == 1
    assert r["loading"] == {"disabled": True, "busy": "true",
                            "minWidth": "320px", "spinner": True,
                            "label": True}
    assert "@keyframes login-spin" in r["spinCss"]
    assert "prefers-reduced-motion: reduce" in r["spinCss"]
    assert ".login-spinner{animation:none!important}" in r["spinCss"]


def test_loi_khoi_phuc_nut_thanh_cong_chuyen_trang():
    r = _run()
    assert r["afterError"] == {
        "disabled": False, "busy": None, "minWidth": "",
        "text": "Đăng nhập", "error": "Sai thong tin dang nhap.",
        "errorShown": True, "resetCalls": 1,
    }
    assert r["callsSecondTry"] == 2
    assert r["hrefAfterSuccess"] == "/study"
    assert r["restoredAfterSuccess"] is True


def test_ban_build_cung_co_guard_spinner():
    built = LOGIN_BUILT.read_text(encoding="utf-8")
    assert "if (submitBtn.disabled) return;" in built
    assert "login-spinner" in built
    assert "aria-busy" in built
    assert not re.search(r"submitBtn\.textContent = 'Đang đăng nhập", built)
