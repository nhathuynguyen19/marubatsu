"""Regression modal dong bo dong ngay + dong bo ngam (Chu tich 21:08 14/12).

Bam Gop tien do = da xac nhan: modal dong ngay ke ca khi /sync/push
cham/treo, ghi lua chon + trusted-device, toast aria-live bao dang dong
bo ngam; loi giu du lieu local + lua chon cho, toast role=alert co nut
Thu lai; reload (check lai voi confirmed da luu) khong hoi lai ma tu
dong bo tiep; bam lap khong push trung.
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
    this.parentNode = null; this._cls = new Set(); this._handlers = {};
    this._attrs = {};
    const self = this;
    this.classList = {
      add: (...c) => c.forEach(x => self._cls.add(x)),
      remove: (...c) => c.forEach(x => self._cls.delete(x)),
      contains: c => self._cls.has(c),
      toggle: (c, force) => { if (force) self._cls.add(c); else self._cls.delete(c); },
    };
  }
  set className(v) { this._cls = new Set(String(v).split(/\s+/).filter(Boolean)); }
  get className() { return [...this._cls].join(" "); }
  get firstChild() { return this.children[0] || null; }
  setAttribute(k, v) { this._attrs[k] = v; this[k] = v; }
  getAttribute(k) { return this._attrs[k] || null; }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  insertBefore(c, ref) {
    c.parentNode = this;
    const i = this.children.indexOf(ref);
    if (i < 0) this.children.push(c); else this.children.splice(i, 0, c);
    return c;
  }
  removeChild(c) {
    const i = this.children.indexOf(c);
    if (i >= 0) this.children.splice(i, 1);
    c.parentNode = null; return c;
  }
  addEventListener(n, f) { (this._handlers[n] = this._handlers[n] || []).push(f); }
  click() { if (this.disabled) return;
    (this._handlers.click || []).forEach(f => f({ stopPropagation() {} })); }
  focus() { document.activeElement = this; }
  find(id) {
    if (this.id === id) return this;
    for (const c of this.children) { const r = c.find && c.find(id); if (r) return r; }
    return null;
  }
  allText() { return this.textContent + this.children.map(c => c.allText()).join(" "); }
}
function makeStore() {
  const m = new Map();
  return { _m: m, getItem: k => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k) };
}
const localStorage = makeStore();
const sessionStorage = makeStore();
const calls = [];
const listeners = {};
const grade = { "w:1": { word_id: "1", mastery_level: "known",
  last_marked_at: "2026-12-14T05:42:00Z", reps: 1, pushed: false },
  "w:2": { word_id: "2", mastery_level: "half",
  last_marked_at: "2026-12-14T05:43:00Z", reps: 1, pushed: false } };
const full = { progress: [{ word_id: "9", mastery_level: "known",
  last_marked_at: "2026-12-12T10:00:00Z", reps: 3, pushed: true }],
  study_states: [] };
let pushMode = "ok"; // ok | slow | fail-once
let releasePush = null;
global.window = global;
window.top = window;
window.localStorage = localStorage;
window.sessionStorage = sessionStorage;
window.location = { port: "", protocol: "http:", hostname: "localhost" };
window.CustomEvent = class { constructor(n, o) { this.type = n; this.detail = o && o.detail; } };
window.addEventListener = (n, f) => { (listeners[n] = listeners[n] || []).push(f); };
window.dispatchEvent = ev => { (listeners[ev.type] || []).forEach(f => f(ev)); return true; };
const head = new El("head"), body = new El("body");
global.document = {
  createElement: t => new El(t), head, body, activeElement: null,
  createEvent: () => ({ initEvent() {} }),
  getElementById: id => head.find(id) || body.find(id),
};
const avatarBtn = new El("button"); avatarBtn.id = "avatarBtn";
const avatarMenu = new El("div"); avatarMenu.id = "avatarMenu";
avatarMenu.classList.add("hidden");
body.appendChild(avatarBtn); body.appendChild(avatarMenu);
window.MarubatsuAuth = {
  currentUser: () => Promise.resolve({ id: "uid1", name: "Huy" }),
  logout: () => Promise.resolve(),
  updateAuthArea: () => {},
  api: (path, opts) => {
    calls.push({ path, method: (opts && opts.method) || "GET",
                 mode: opts && opts.body && opts.body.mode });
    if (path === "/sync/push") {
      if (pushMode === "slow") return new Promise(res => {
        releasePush = () => res(JSON.parse(JSON.stringify(full))); });
      if (pushMode === "fail-once") { pushMode = "ok";
        return Promise.reject(new Error("net")); }
      return Promise.resolve(JSON.parse(JSON.stringify(full)));
    }
    if (path === "/sync/full") return Promise.resolve(JSON.parse(JSON.stringify(full)));
    return Promise.resolve({});
  },
};
function seed(extra) {
  localStorage.setItem("marubatsu-grade-cache-v1", JSON.stringify(grade));
  localStorage.setItem("marubatsu-study-state-v1", JSON.stringify({ word_id: "1" }));
  localStorage.setItem("marubatsu-grade-cache-owner-v1", "guest");
  Object.entries(extra || {}).forEach(([k, v]) => localStorage.setItem(k, v));
}
const tick = () => new Promise(r => setTimeout(r, 20));
function snap() {
  const banner = document.getElementById("syncBanner");
  const toast = document.getElementById("syncToast");
  return {
    bannerVisible: !!banner && !banner.classList.contains("hidden"),
    modalOpen: M.isOpen(),
    syncing: M.isSyncing(),
    pending: M.getPending(),
    toastVisible: !!toast && !toast.classList.contains("hidden"),
    toastText: toast ? toast.allText() : "",
    toastRole: toast ? toast.getAttribute("role") : null,
    toastLive: toast ? toast.getAttribute("aria-live") : null,
    retry: !!document.getElementById("syncToastRetry"),
    confirmed: localStorage.getItem("marubatsu-sync-confirmed-v1:uid1"),
    trusted: localStorage.getItem("marubatsu-trusted-device-v1:uid1"),
    owner: localStorage.getItem("marubatsu-grade-cache-owner-v1"),
    gradeKeys: Object.keys(JSON.parse(localStorage.getItem("marubatsu-grade-cache-v1") || "{}")),
    focused: document.activeElement && document.activeElement.id,
    calls: calls.slice(),
  };
}
if (scenario === "reload-confirmed") {
  seed({ "marubatsu-sync-pending-v1:uid1": "2026-12-14T14:00:00Z",
         "marubatsu-sync-confirmed-v1:uid1":
           JSON.stringify({ choice: "merge", trusted: false, at: "2026-12-14T14:00:00Z" }) });
} else {
  seed({});
}
eval(fs.readFileSync(process.argv[3], "utf8"));
const M = window.MarubatsuSyncModal;
(async () => {
  let result = {};
  if (scenario === "slow-close") {
    pushMode = "slow";
    await M.check();
    const p = M.openChoices(); await tick();
    document.getElementById("syncModalContinue").click(); await tick();
    document.getElementById("syncModalTrustDevice").checked = true;
    const confirm = document.getElementById("syncModalConfirm");
    confirm.click();
    result.res = await p; await tick();
    result.duringSlow = snap();
    /* Bam lap nut cu (da dong) khong push trung. */
    confirm.click(); await tick();
    result.afterDouble = snap();
    releasePush(); await tick(); await tick();
    result.afterDone = snap();
  } else if (scenario === "error-retry") {
    pushMode = "fail-once";
    await M.check();
    const p = M.openChoices(); await tick();
    document.getElementById("syncModalContinue").click(); await tick();
    document.getElementById("syncModalConfirm").click();
    result.res = await p; await tick(); await tick();
    result.afterFail = snap();
    document.getElementById("syncToastRetry").click();
    await tick(); await tick();
    result.afterRetry = snap();
  } else if (scenario === "reload-confirmed") {
    result.res = await M.check();
    await tick(); await tick();
    result.after = snap();
  }
  console.log(JSON.stringify(result));
  process.exit(0);
})();
"""


def _run(scenario):
    node = shutil.which("node")
    if not node:
        pytest.skip("node khong co")
    harness = ROOT / "tests" / "_sync_close_bg_harness.js"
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


def test_confirm_closes_modal_immediately_syncs_background_slow():
    r = _run("slow-close")
    d = r["duringSlow"]
    assert r["res"]["choice"] == "syncing"
    assert d["modalOpen"] is False  # dong ngay du push dang treo
    assert d["bannerVisible"] is False
    assert d["syncing"] is True
    assert d["toastVisible"] is True
    assert "Đang đồng bộ ngầm" in d["toastText"]
    assert "đồng bộ ngầm" in d["toastText"]
    assert d["toastLive"] == "polite"
    assert d["confirmed"] and json.loads(d["confirmed"])["choice"] == "merge"
    assert d["trusted"] and json.loads(d["trusted"])["trusted"] is True
    pushes = [c for c in r["afterDouble"]["calls"] if c["path"] == "/sync/push"]
    assert len(pushes) == 1  # bam lap khong push trung
    a = r["afterDone"]
    assert a["syncing"] is False and a["confirmed"] is None
    assert a["owner"] == "user:uid1"
    assert "Đã đồng bộ" in a["toastText"]


def test_error_keeps_local_and_confirmed_retry_succeeds():
    r = _run("error-retry")
    f = r["afterFail"]
    assert r["res"]["choice"] == "syncing"
    assert f["modalOpen"] is False  # loi khong mo lai modal treo
    assert f["toastRole"] == "alert" and f["retry"] is True
    assert "Thử lại" in f["toastText"]
    assert f["confirmed"] and json.loads(f["confirmed"])["choice"] == "merge"
    assert set(f["gradeKeys"]) == {"w:1", "w:2"}  # khong mat tien do local
    a = r["afterRetry"]
    assert a["confirmed"] is None and a["owner"] == "user:uid1"
    assert "Đã đồng bộ" in a["toastText"]


def test_reload_confirmed_syncs_without_asking_again():
    r = _run("reload-confirmed")
    a = r["after"]
    assert r["res"]["reason"] == "confirmed-syncing"
    assert a["modalOpen"] is False and a["bannerVisible"] is False
    assert a["pending"] is None
    assert [c["path"] for c in a["calls"]] == ["/sync/push"]
    assert a["confirmed"] is None and a["owner"] == "user:uid1"
