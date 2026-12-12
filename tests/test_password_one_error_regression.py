"""Regression UX mat khau mot loi uu tien (PR #167, Chu tich 12/12).

Chay doan kiem tra mat khau that trong auth.js bang node + DOM mock:
chi MOT loi dau tien theo thu tu 8 ky tu -> chu hoa -> chu thuong ->
chu so -> ky tu dac biet -> nhap lai khop; chu 11px nghieng do ngay
tren o nhap, vien do/xanh, chua go thi khong bao loi.
Truoc day auth.js liet ke ca 6 dong dieu kien duoi o nhap.
"""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AUTH = ROOT / "frontend/assets/auth.js"

HARNESS = r"""
const fs = require("fs");
class El {
  constructor(tag) {
    this.tagName = tag; this.id = ""; this.value = ""; this.textContent = "";
    this.style = {}; this.attrs = {}; this.handlers = {};
    this.parentElement = { style: {} };
    const self = this; this._cls = new Set();
    this.classList = {
      add: (...c) => c.forEach(x => self._cls.add(x)),
      remove: (...c) => c.forEach(x => self._cls.delete(x)),
      contains: c => self._cls.has(c),
    };
  }
  set className(v) { this._cls = new Set(String(v).split(/\s+/).filter(Boolean)); }
  get className() { return [...this._cls].join(" "); }
  setAttribute(k, v) { this.attrs[k] = v; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(n, f) { (this.handlers[n] = this.handlers[n] || []).push(f); }
  insertAdjacentElement(pos, el) { this.inserted = { pos, el }; }
  input(v) { this.value = v; (this.handlers.input || []).forEach(f => f()); }
}
const pw = new El("input"), pw2 = new El("input");
let box = null;
global.window = global;
window.getComputedStyle = () => ({ position: "static" });
global.document = {
  readyState: "complete",
  querySelectorAll: sel => sel.includes("new-password") ? [pw, pw2] : [],
  getElementById: id => (id === "pwRules" ? box : null),
  createElement: tag => { box = new El(tag); return box; },
  addEventListener: () => {},
};
const src = fs.readFileSync(process.argv[2], "utf8");
const marker = src.indexOf('input[autocomplete="new-password"]');
if (marker < 0) throw new Error("khong thay doan kiem tra mat khau");
eval(src.slice(src.lastIndexOf("(function () {", marker)));
const snap = () => ({
  text: box.textContent, hidden: box.classList.contains("hidden"),
  pwBorder: pw.style.borderColor || "", pw2Border: pw2.style.borderColor || "",
  pwInvalid: pw.getAttribute("aria-invalid"),
  pw2Invalid: pw2.getAttribute("aria-invalid"),
});
const steps = { initial: snap() };
pw.input("abc"); steps.len = snap();
pw.input("abcdefgh"); steps.upper = snap();
pw.input("ABCDEFGH"); steps.lower = snap();
pw.input("Abcdefgh"); steps.digit = snap();
pw.input("Abcdefg1"); steps.special = snap();
pw.input("Abcdefg1!"); steps.okNoConfirm = snap();
pw2.input("Abcdefg1?"); steps.mismatch = snap();
pw2.input("Abcdefg1!"); steps.match = snap();
console.log(JSON.stringify({
  steps,
  box: { tag: box.tagName, pos: pw.inserted.pos,
         css: box.style.cssText, live: box.getAttribute("aria-live"),
         parentPos: pw.parentElement.style.position },
}));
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
        out = subprocess.run([node, harness, str(AUTH)],
                             capture_output=True, text=True, timeout=30)
    finally:
        Path(harness).unlink(missing_ok=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_chi_mot_loi_dau_tien_theo_thu_tu():
    s = _run()["steps"]
    # Chua go: khong bao loi, khong vien.
    assert s["initial"] == {"text": "", "hidden": True, "pwBorder": "",
                            "pw2Border": "", "pwInvalid": None,
                            "pw2Invalid": None}
    expected = [
        ("len", "✗ Ít nhất 8 ký tự"),
        ("upper", "✗ Cần có chữ hoa"),
        ("lower", "✗ Cần có chữ thường"),
        ("digit", "✗ Cần có chữ số"),
        ("special", "✗ Cần có ký tự đặc biệt"),
        ("mismatch", "✗ Nhập lại chưa khớp"),
    ]
    for step, text in expected:
        assert s[step]["text"] == text, step
        assert s[step]["hidden"] is False, step
        assert s[step]["pwBorder"] == "#dc2626", step
        assert s[step]["pwInvalid"] == "true", step
    # Dat ma chua nhap lai: khong bao "chua khop", vien xanh.
    assert s["okNoConfirm"]["hidden"] is True
    assert s["okNoConfirm"]["text"] == ""
    assert s["okNoConfirm"]["pwBorder"] == "#16a34a"
    assert s["okNoConfirm"]["pw2Border"] == ""
    assert s["okNoConfirm"]["pw2Invalid"] is None
    # Nhap lai khop: an loi, ca hai vien xanh.
    assert s["match"]["hidden"] is True
    assert s["match"]["pwBorder"] == "#16a34a"
    assert s["match"]["pw2Border"] == "#16a34a"
    assert s["match"]["pw2Invalid"] == "false"
    assert s["mismatch"]["pw2Border"] == "#dc2626"


def test_loi_nho_nghieng_tren_o_khong_liet_ke_sau_dong():
    r = _run()
    assert r["box"]["tag"] == "p"          # khong phai <ul> 6 dong cu
    assert r["box"]["pos"] == "beforebegin"  # ngay tren o nhap
    assert "font-size:11px" in r["box"]["css"]
    assert "font-style:italic" in r["box"]["css"]
    assert r["box"]["live"] == "polite"
    auth = AUTH.read_text(encoding="utf-8")
    assert 'data-rule="len"' not in auth
    assert "Nhập lại mật khẩu khớp</li>" not in auth
    # Hint thua duoi o mat khau dang ky da bo (loi da bao tren o).
    register = (ROOT / "frontend/src/content/register/index.html").read_text(
        encoding="utf-8")
    assert "Mật khẩu ít nhất 8 ký tự.</p>" not in register
