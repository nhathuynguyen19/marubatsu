"""Regression dang xuat/dang nhap nhieu tab (PR #253).

Chay auth.js that trong node + DOM/storage/fetch mock, mo phong
storage event tu tab khac:
- tab khac dang xuat: tab nay bo avatar/token ngay, /auth/me cu tra
  ve sau do khong duoc lam avatar hien lai (race authStateVersion);
- tab khac dang nhap tai khoan khac: tab nay nap user/avatar moi;
- refresh token xoay vong (cu -> moi) khong ve lai vung auth;
- storage.clear() o tab khac: tab nay ve trang thai dang xuat.
Truoc day tab con lai giu avatar/access token cua phien da dang xuat.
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
  constructor() {
    this.innerHTML = ""; this.textContent = ""; this.style = {};
    const self = this; this._cls = new Set();
    this.classList = {
      add: (...c) => c.forEach(x => self._cls.add(x)),
      remove: (...c) => c.forEach(x => self._cls.delete(x)),
      contains: c => self._cls.has(c),
      toggle: (c, on) => { on ? self._cls.add(c) : self._cls.delete(c); },
    };
  }
  setAttribute() {} addEventListener() {} appendChild(c) { return c; }
}
function storage(map) {
  return {
    getItem: k => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: k => map.delete(k),
  };
}
const local = new Map(), session = new Map();
const userA = { id: "a1", name: "An Nguyen", email: "a@example.com", role: "user" };
const userB = { id: "b2", name: "Binh Tran", email: "b@example.com", role: "user" };
const future = Date.now() + 3600e3;
local.set("marubatsu-refresh-token", "refresh-a");
local.set("marubatsu-me", JSON.stringify(userA));
local.set("marubatsu-access-token-shared",
          JSON.stringify({ token: "access-a", expiresAt: future }));
session.set("marubatsu-access-token",
            JSON.stringify({ token: "access-a", expiresAt: future }));

const area = new El();
const listeners = {};
let meDeferred = null, meCalls = 0;
global.window = global;
window.self = window; window.top = window;
window.location = { port: "", protocol: "http:", hostname: "localhost",
                    pathname: "/", search: "", href: "" };
window.localStorage = storage(local);
window.sessionStorage = storage(session);
global.localStorage = window.localStorage;
global.sessionStorage = window.sessionStorage;
global.navigator = {};
window.addEventListener = (n, f) => { (listeners[n] = listeners[n] || []).push(f); };
global.document = {
  readyState: "loading", currentScript: null,
  documentElement: new El(), head: new El(),
  getElementById: id => (id === "authArea" ? area : null),
  querySelector: () => null, querySelectorAll: () => [],
  createElement: () => new El(), addEventListener: () => {},
};
global.fetch = url => {
  if (String(url).includes("/auth/me")) {
    meCalls += 1;
    if (meCalls === 1) {
      return new Promise(res => { meDeferred = res; });
    }
    const u = JSON.parse(local.get("marubatsu-me") || "null");
    return Promise.resolve({ ok: !!u, status: u ? 200 : 401,
                             json: () => Promise.resolve(u || {}) });
  }
  return Promise.resolve({ ok: true, status: 200,
                           json: () => Promise.resolve({}) });
};
eval(fs.readFileSync(process.argv[2], "utf8"));
const Auth = window.MarubatsuAuth;
const tick = () => new Promise(r => setTimeout(r, 20));
const fireStorage = e => (listeners.storage || []).forEach(f => f(e));
(async () => {
  const r = {};
  await Auth.updateAuthArea(); await tick();
  r.initialAvatar = area.innerHTML.includes("avatarBtn");
  r.initialMeCalls = meCalls;

  // Refresh xoay vong o tab khac: khong ve lai, khong goi /auth/me lai.
  local.set("marubatsu-refresh-token", "refresh-a2");
  fireStorage({ key: "marubatsu-refresh-token",
                oldValue: "refresh-a", newValue: "refresh-a2" });
  await tick();
  r.rotationKeepsAvatar = area.innerHTML.includes("avatarBtn");
  r.rotationMeCalls = meCalls;

  // Tab khac dang xuat: storage da bi xoa truoc khi event toi tab nay.
  local.delete("marubatsu-refresh-token");
  local.delete("marubatsu-me");
  local.delete("marubatsu-access-token-shared");
  fireStorage({ key: "marubatsu-refresh-token",
                oldValue: "refresh-a2", newValue: null });
  await tick();
  r.afterLogoutLoginBtn = area.innerHTML.includes("Đăng nhập");
  r.afterLogoutSession = session.has("marubatsu-access-token");
  r.afterLogoutUser = await Auth.currentUser();

  // /auth/me cu (truoc dang xuat) tra ve muon: khong hoi sinh avatar/cache.
  meDeferred({ ok: true, status: 200, json: () => Promise.resolve(userA) });
  await tick();
  r.staleMeLoginBtn = area.innerHTML.includes("Đăng nhập");
  r.staleMeCached = local.has("marubatsu-me");
  r.staleMeUser = await Auth.currentUser();

  // Tab khac dang nhap tai khoan B.
  local.set("marubatsu-refresh-token", "refresh-b");
  local.set("marubatsu-me", JSON.stringify(userB));
  local.set("marubatsu-access-token-shared",
            JSON.stringify({ token: "access-b", expiresAt: future }));
  fireStorage({ key: "marubatsu-refresh-token",
                oldValue: null, newValue: "refresh-b" });
  await tick();
  r.reloginAvatarB = area.innerHTML.includes("Binh Tran");
  r.reloginUserId = (await Auth.currentUser() || {}).id || null;

  // Tab khac storage.clear().
  local.clear();
  fireStorage({ key: null, oldValue: null, newValue: null });
  await tick();
  r.clearLoginBtn = area.innerHTML.includes("Đăng nhập");
  r.clearUser = await Auth.currentUser();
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
        out = subprocess.run([node, harness, str(AUTH)],
                             capture_output=True, text=True, timeout=30)
    finally:
        Path(harness).unlink(missing_ok=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_tab_khac_dang_xuat_va_race_auth_me_cu():
    r = _run()
    assert r["initialAvatar"] is True
    assert r["afterLogoutLoginBtn"] is True
    assert r["afterLogoutSession"] is False
    assert r["afterLogoutUser"] is None
    # Ket qua /auth/me cu khong duoc ghi lai cache/avatar sau dang xuat.
    assert r["staleMeLoginBtn"] is True
    assert r["staleMeCached"] is False
    assert r["staleMeUser"] is None


def test_tab_khac_dang_nhap_xoay_token_va_clear():
    r = _run()
    # Xoay refresh token khong phai dang nhap/xuat: giu nguyen vung auth.
    assert r["rotationKeepsAvatar"] is True
    assert r["rotationMeCalls"] == r["initialMeCalls"]
    assert r["reloginAvatarB"] is True
    assert r["reloginUserId"] == "b2"
    assert r["clearLoginBtn"] is True
    assert r["clearUser"] is None
