"""Regression tu dong bo lai khi co mang (Chu tich 09:32 13/12).

Trinh tu loi goc (checkpoints/auto-sync-con-thieu.md): push loi mang
giu pushed=false, mang tro lai + su kien online KHONG push lai (0
listener), phai cho trigger sau. Nay listener online tu push lai ngay
CHI ca dung chu (cache gan dung tai khoan) / may tin cay dung tai
khoan; khach, pending cho chon, may chua tin cay + local chua gan,
cache tai khoan khac tuyet doi khong tu push.
Chay sync-modal.js that trong node voi DOM/localStorage/API mock.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r"""
const fs = require("fs");
const scenario = process.argv[2];
class El {
  constructor(tag) {
    this.tagName = tag; this.children = []; this.style = {}; this.id = "";
    this.textContent = ""; this.disabled = false; this.checked = false;
    this._cls = new Set(); this._handlers = {};
    const self = this;
    this.classList = {
      add: (...c) => c.forEach(x => self._cls.add(x)),
      remove: (...c) => c.forEach(x => self._cls.delete(x)),
      contains: c => self._cls.has(c),
    };
  }
  set className(v) { this._cls = new Set(String(v).split(/\s+/).filter(Boolean)); }
  get className() { return [...this._cls].join(" "); }
  setAttribute(k, v) { this[k] = v; }
  appendChild(c) { this.children.push(c); return c; }
  addEventListener(n, f) { (this._handlers[n] = this._handlers[n] || []).push(f); }
  click() { (this._handlers.click || []).forEach(f => f()); }
  find(id) {
    if (this.id === id) return this;
    for (const c of this.children) { const r = c.find && c.find(id); if (r) return r; }
    return null;
  }
}
const store = new Map();
const localStorage = {
  getItem: k => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: k => store.delete(k),
};
const calls = [];
const listeners = {};
const grade = { "w:1": { word_id: "1", mastery_level: "known",
  last_marked_at: "2026-12-12T10:00:00Z", reps: 1, pushed: false } };
const full = { progress: [{ word_id: "1", mastery_level: "known",
  last_marked_at: "2026-12-12T10:00:00Z", reps: 1, pushed: true }],
  study_states: [] };
let uid = "uid1";
let pushFails = scenario === "online-owner";
global.window = global;
window.top = window;
window.localStorage = localStorage;
window.location = { port: "", protocol: "http:", hostname: "localhost" };
window.CustomEvent = class { constructor(n, o) { this.type = n; this.detail = o && o.detail; } };
window.addEventListener = (n, f) => { (listeners[n] = listeners[n] || []).push(f); };
window.dispatchEvent = ev => { (listeners[ev.type] || []).slice().forEach(f => f(ev)); return true; };
global.document = {
  createElement: t => new El(t),
  body: new El("body"),
  createEvent: () => ({ initEvent() {} }),
};
window.MarubatsuAuth = {
  currentUser: () => Promise.resolve(scenario === "online-guest" ? null : { id: uid }),
  logout: () => Promise.resolve(),
  api: (path, opts) => {
    calls.push({ path, method: (opts && opts.method) || "GET" });
    if (path.indexOf("/sync/push") === 0 && pushFails) {
      pushFails = false;
      return Promise.reject(new Error("network down"));
    }
    if (path === "/sync/full") return Promise.resolve(JSON.parse(JSON.stringify(full)));
    if (path.indexOf("/sync/push") === 0) return Promise.resolve(JSON.parse(JSON.stringify(full)));
    return Promise.resolve({});
  },
};
function seed(owner, extra, pushed) {
  const g = JSON.parse(JSON.stringify(grade));
  if (pushed) g["w:1"].pushed = true;
  store.set("marubatsu-grade-cache-v1", JSON.stringify(g));
  store.set("marubatsu-study-state-v1", JSON.stringify({ word_id: "1" }));
  if (owner) store.set("marubatsu-grade-cache-owner-v1", owner);
  Object.entries(extra || {}).forEach(([k, v]) => store.set(k, v));
}
if (scenario === "online-owner" || scenario === "online-nothing") {
  seed("user:uid1", {}, scenario === "online-nothing");
} else if (scenario === "online-trusted") {
  seed("guest", { "marubatsu-trusted-device-v1:uid1": JSON.stringify({ trusted: true }) });
} else if (scenario === "online-untrusted" || scenario === "online-guest") {
  seed("guest", {});
} else if (scenario === "online-pending") {
  seed("guest", { "marubatsu-sync-pending-v1:uid1": "2026-12-13T09:00:00Z" });
} else if (scenario === "online-other-account") {
  uid = "uid2";
  seed("user:uid1", { "marubatsu-trusted-device-v1:uid2": JSON.stringify({ trusted: true }) });
}
eval(fs.readFileSync(process.argv[3], "utf8"));
const M = window.MarubatsuSyncModal;
const wait = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const result = { onlineListeners: (listeners.online || []).length };
  if (scenario === "online-owner") {
    // Mat mang: push dau tien loi, du lieu giu pushed=false.
    result.first = await M.syncNow({ skipCheck: true, notify: false });
    result.afterFail = JSON.parse(store.get("marubatsu-grade-cache-v1"))["w:1"].pushed;
    result.callsAfterFail = calls.length;
  }
  // Co mang lai.
  window.dispatchEvent(new window.CustomEvent("online", { detail: {} }));
  await wait(700);
  result.calls = calls;
  result.pushed = JSON.parse(store.get("marubatsu-grade-cache-v1"))["w:1"].pushed;
  result.owner = store.get("marubatsu-grade-cache-owner-v1") || null;
  result.lastSync = store.get("marubatsu-last-sync-at") || null;
  result.modalOpen = M.isOpen();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e); process.exit(1); });
"""


def _run(scenario):
    node = shutil.which("node")
    if not node:
        pytest.skip("node khong co")
    harness = ROOT / "tests" / "_sync_online_harness.js"
    harness.write_text(HARNESS, encoding="utf-8")
    try:
        out = subprocess.run(
            [node, str(harness), scenario,
             str(ROOT / "frontend/assets/sync-modal.js")],
            capture_output=True, text=True, timeout=30)
    finally:
        harness.unlink(missing_ok=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def _pushes(r):
    return [c for c in r["calls"] if c["path"].startswith("/sync/push")]


def test_online_retries_after_network_failure_for_owner():
    r = _run("online-owner")
    assert r["onlineListeners"] == 1
    assert r["callsAfterFail"] == 1
    assert r["afterFail"] is False  # loi mang khong mat tien do
    assert len(_pushes(r)) == 2  # online tu push lai ngay
    assert r["pushed"] is True
    assert r["lastSync"]  # moc Dong bo lan cuoi cap nhat theo


def test_online_pushes_for_trusted_device_unattached():
    r = _run("online-trusted")
    assert len(_pushes(r)) == 1
    assert r["pushed"] is True
    assert r["owner"] == "user:uid1"


def test_online_never_pushes_untrusted_unattached():
    r = _run("online-untrusted")
    assert r["calls"] == []
    assert r["pushed"] is False


def test_online_never_pushes_for_guest():
    r = _run("online-guest")
    assert r["calls"] == []
    assert r["pushed"] is False


def test_online_never_pushes_while_pending_choice():
    r = _run("online-pending")
    assert r["calls"] == []
    assert r["pushed"] is False


def test_online_never_pushes_other_account_cache():
    r = _run("online-other-account")
    assert r["calls"] == []
    assert r["pushed"] is False
    assert r["owner"] == "user:uid1"


def test_online_noop_when_nothing_unpushed():
    r = _run("online-nothing")
    assert r["calls"] == []
