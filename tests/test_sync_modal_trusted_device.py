"""Regression modal dong bo may tin cay (Chu tich 12/12 18:03).

Chay sync-modal.js that trong node voi DOM/localStorage/API mock:
- may ca nhan tin cay (dung tai khoan): tu gop, khong modal, gan owner.
- may chung chua tin cay: local chua gan tai khoan hien banner khong
  chan (13/12, thay modal dot ngot), ke ca da chon lan truoc + da trung
  DB; syncNow skipCheck khong tu day.
- tai khoan khac: khong tu gop cache nguoi truoc, thay bang /sync/full.
- catalog-updated (sua database/catalog): khong kich hoat modal/fetch.
- chon "Day la may cua toi" o buoc 2 xac nhan gop: ghi trusted dung uid.
- dang xuat may chung xoa cache tai khoan, may tin cay giu (auth.js).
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
    this._cls = new Set(); this._handlers = {}; this.parentNode = null;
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
  get firstChild() { return this.children[0] || null; }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  insertBefore(c, ref) { c.parentNode = this; const i = this.children.indexOf(ref);
    if (i < 0) this.children.push(c); else this.children.splice(i, 0, c); return c; }
  removeChild(c) { const i = this.children.indexOf(c);
    if (i >= 0) this.children.splice(i, 1); c.parentNode = null; return c; }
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
global.window = global;
window.top = window;
window.localStorage = localStorage;
window.sessionStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} };
window.location = { port: "", protocol: "http:", hostname: "localhost" };
window.CustomEvent = class { constructor(n, o) { this.type = n; this.detail = o && o.detail; } };
window.addEventListener = (n, f) => { (listeners[n] = listeners[n] || []).push(f); };
window.dispatchEvent = ev => { (listeners[ev.type] || []).forEach(f => f(ev)); return true; };
global.document = {
  createElement: t => new El(t),
  head: new El("head"),
  body: new El("body"),
  createEvent: () => ({ initEvent() {} }),
  getElementById: id => document.head.find(id) || document.body.find(id),
};
window.MarubatsuAuth = {
  currentUser: () => Promise.resolve({ id: uid }),
  logout: () => Promise.resolve(),
  api: (path, opts) => {
    calls.push({ path, method: (opts && opts.method) || "GET",
                 mode: opts && opts.body && opts.body.mode });
    if (path === "/sync/full") return Promise.resolve(JSON.parse(JSON.stringify(full)));
    if (path === "/sync/push") return Promise.resolve(JSON.parse(JSON.stringify(full)));
    return Promise.resolve({});
  },
};
function seed(owner, extra) {
  store.set("marubatsu-grade-cache-v1", JSON.stringify(grade));
  store.set("marubatsu-study-state-v1", JSON.stringify({ word_id: "1" }));
  if (owner) store.set("marubatsu-grade-cache-owner-v1", owner);
  Object.entries(extra || {}).forEach(([k, v]) => store.set(k, v));
}
if (scenario === "trusted") {
  seed("guest", { "marubatsu-trusted-device-v1:uid1": JSON.stringify({ trusted: true }) });
} else if (scenario === "shared") {
  seed("guest", { "marubatsu-sync-choice-v1:uid1":
    JSON.stringify({ choice: "synced", at: "2026-12-12T11:00:00Z" }) });
} else if (scenario === "other-account") {
  uid = "uid2";
  seed("user:uid1", { "marubatsu-trusted-device-v1:uid1": JSON.stringify({ trusted: true }) });
} else if (scenario === "catalog" || scenario === "skipcheck" || scenario === "trust-choice") {
  seed("guest", {});
}
eval(fs.readFileSync(process.argv[3], "utf8"));
const M = window.MarubatsuSyncModal;
(async () => {
  let result = {};
  if (scenario === "catalog") {
    window.dispatchEvent(new window.CustomEvent("marubatsu:catalog-updated", { detail: {} }));
    await new Promise(r => setTimeout(r, 20));
    result = { shown: M.isOpen(), calls };
  } else if (scenario === "skipcheck") {
    result = { res: await M.syncNow({ skipCheck: true, notify: false }), calls };
  } else if (scenario === "trust-choice") {
    const checkRes = await M.check();
    const banner = document.body.find("syncBanner");
    result.bannerVisible = !!banner && !banner.classList.contains("hidden");
    result.modalBefore = M.isOpen();
    const p = M.openChoices();
    await new Promise(r => setTimeout(r, 20));
    result.modalOpen = M.isOpen();
    result.hasBoxStep1 = !!document.body.find("syncModalTrustDevice");
    document.body.find("syncModalContinue").click();
    await new Promise(r => setTimeout(r, 20));
    const box = document.body.find("syncModalTrustDevice");
    result.hasBox = !!box;
    if (box) box.checked = true;
    document.body.find("syncModalConfirm").click();
    result.res = await p;
    await new Promise(r => setTimeout(r, 30)); // dong bo ngam xong
    result.trusted = store.get("marubatsu-trusted-device-v1:uid1") || null;
    result.owner = store.get("marubatsu-grade-cache-owner-v1") || null;
    result.calls = calls;
  } else {
    const p = M.check();
    await new Promise(r => setTimeout(r, 20));
    result.modalOpen = M.isOpen();
    const banner = document.body.find("syncBanner");
    result.bannerVisible = !!banner && !banner.classList.contains("hidden");
    result.res = await p;
    result.owner = store.get("marubatsu-grade-cache-owner-v1") || null;
    result.calls = calls;
  }
  console.log(JSON.stringify(result));
})();
"""


def _run(scenario):
    node = shutil.which("node")
    if not node:
        pytest.skip("node khong co")
    harness = ROOT / "tests" / "_sync_trusted_harness.js"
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


def test_trusted_personal_device_auto_syncs_without_modal():
    r = _run("trusted")
    assert r["modalOpen"] is False
    assert r["res"]["reason"] == "trusted-auto-sync"
    assert r["owner"] == "user:uid1"
    assert any(c["path"] == "/sync/push" and c["mode"] == "merge" for c in r["calls"])


def test_shared_untrusted_banner_even_if_chosen_before_and_in_db():
    r = _run("shared")
    assert r["modalOpen"] is False
    assert r["bannerVisible"] is True
    assert r["res"]["pending"] is True
    assert not any(c["path"] == "/sync/push" for c in r["calls"])


def test_other_account_never_auto_merges_previous_cache():
    r = _run("other-account")
    assert r["modalOpen"] is False
    assert r["res"]["reason"] == "owner-mismatch"
    assert r["owner"] == "user:uid2"
    assert not any(c["path"] == "/sync/push" for c in r["calls"])


def test_catalog_update_does_not_trigger_modal():
    r = _run("catalog")
    assert r["shown"] is False
    assert r["calls"] == []


def test_skipcheck_push_blocked_on_untrusted_unattached():
    r = _run("skipcheck")
    assert r["res"]["skipped"] is True
    assert r["res"]["reason"] == "untrusted-unattached"
    assert r["calls"] == []


def test_choosing_my_device_in_modal_records_trust_for_account():
    r = _run("trust-choice")
    assert r["bannerVisible"] is True and r["modalBefore"] is False
    assert r["modalOpen"] is True and r["hasBoxStep1"] is False
    assert r["hasBox"] is True
    assert r["res"]["choice"] == "syncing"  # dong ngay, dong bo ngam
    assert json.loads(r["trusted"])["trusted"] is True
    assert r["owner"] == "user:uid1"


def test_logout_shared_clears_account_cache_trusted_keeps():
    auth = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")
    assert "marubatsu-trusted-device-v1:" in auth
    i = auth.index("function clearAccountOwnedCaches()")
    body = auth[i:auth.index("function clearTokens()", i)]
    assert "if (!trusted) clearProgressCaches(uid)" in body
    # Helper xoa ca custom/sidebar/pull watermark/heal marker (16/12):
    # sot cac cache nay lam progress server khong duoc keo lai.
    for key in ("marubatsu-grade-cache-v1", "marubatsu-study-state-v1",
                "marubatsu-grade-cache-owner-v1",
                "marubatsu-custom-cache-v1", "marubatsu-sidebar-stats",
                "marubatsu-progress-pull-at-v1:",
                "marubatsu-progress-heal-v1:"):
        assert key in auth


def test_sync_modal_a11y_labelledby_focus_live_alert():
    """Modal 2 buoc phai co ten cho trinh doc man hinh, focus vao tieu
    de khi mo/doi buoc, busy aria-live, loi role=alert (phan con thieu
    tu cay sync-trusted-design ban cu)."""
    sync = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")
    assert 'overlay.setAttribute("aria-labelledby", "syncModalTitle")' in sync
    assert 'title.id = "syncModalTitle"' in sync
    assert sync.count("modalTitle(") >= 4  # helper + buoc 1 + buoc 2 gop/bo
    assert 'title.setAttribute("tabindex", "-1")' in sync
    assert "function focusModalTitle()" in sync
    assert sync.count("focusModalTitle();") >= 3  # mo + buoc 2 + quay lai
    assert sync.count('busy.setAttribute("aria-live", "polite")') == 2
    assert sync.count('err.setAttribute("role", "alert")') == 2
