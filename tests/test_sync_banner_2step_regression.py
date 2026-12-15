"""Regression banner dong bo + modal 2 buoc (Chu tich duyet mock 13/12 05:56).

Chay sync-modal.js that trong node voi DOM/localStorage/sessionStorage/API mock:
- khach hoc -> dang nhap may chua tin cay: banner khong chan, khong modal,
  khong push truoc xac nhan; cham vang avatar + the viec cho profile.
- De sau: banner an trong phien, pending con, mo lai tu profile.
- Buoc 1 cham phuong an chi chon, chua doi du lieu; buoc 2 xac nhan rieng.
- Xac nhan gop + checkbox may cua toi: trusted dung uid, gan owner.
- Xac nhan khong dung: canh bao do buoc 2, thay cache bang /sync/full.
- Dang xuat tu modal: khong push, giu du lieu local.
- Dung chu (owner user:<uid>) local moi hon: tu sync nen, khong banner.
- Tai khoan khac: khong gop cache nguoi truoc.
- Catalog-updated: khong banner/fetch. Loi mang khi gop/loai bo: giu
  pending + du lieu.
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
  setAttribute(k, v) { this[k] = v; }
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
  click() { (this._handlers.click || []).forEach(f => f({ stopPropagation() {} })); }
  find(id) {
    if (this.id === id) return this;
    for (const c of this.children) { const r = c.find && c.find(id); if (r) return r; }
    return null;
  }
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
  last_marked_at: "2026-12-13T05:42:00Z", reps: 1, pushed: false },
  "w:2": { word_id: "2", mastery_level: "half",
  last_marked_at: "2026-12-13T05:43:00Z", reps: 1, pushed: false } };
const full = { progress: [{ word_id: "9", mastery_level: "known",
  last_marked_at: "2026-12-12T10:00:00Z", reps: 3, pushed: true }],
  study_states: [] };
let uid = "uid1";
let failPush = false, failFull = false;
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
  createElement: t => new El(t), head, body,
  createEvent: () => ({ initEvent() {} }),
  getElementById: id => head.find(id) || body.find(id),
};
/* Fixture avatar + dropdown profile nhu auth.js render. */
const avatarBtn = new El("button"); avatarBtn.id = "avatarBtn";
const avatarMenu = new El("div"); avatarMenu.id = "avatarMenu";
avatarMenu.classList.add("hidden");
const profileItem = new El("a"); profileItem.id = "profileItem";
avatarMenu.appendChild(profileItem);
body.appendChild(avatarBtn); body.appendChild(avatarMenu);
window.MarubatsuAuth = {
  currentUser: () => Promise.resolve(uid ? { id: uid, name: "Huy" } : null),
  logout: () => Promise.resolve(),
  updateAuthArea: () => {},
  api: (path, opts) => {
    calls.push({ path, method: (opts && opts.method) || "GET",
                 mode: opts && opts.body && opts.body.mode });
    if (path === "/sync/full") {
      if (failFull) return Promise.reject(new Error("net"));
      return Promise.resolve(JSON.parse(JSON.stringify(full)));
    }
    if (path === "/sync/push") {
      if (failPush) return Promise.reject(new Error("net"));
      return Promise.resolve(JSON.parse(JSON.stringify(full)));
    }
    return Promise.resolve({});
  },
};
function seed(owner, extra) {
  localStorage.setItem("marubatsu-grade-cache-v1", JSON.stringify(grade));
  localStorage.setItem("marubatsu-study-state-v1", JSON.stringify({ word_id: "1" }));
  if (owner) localStorage.setItem("marubatsu-grade-cache-owner-v1", owner);
  Object.entries(extra || {}).forEach(([k, v]) => localStorage.setItem(k, v));
}
const tick = () => new Promise(r => setTimeout(r, 20));
function snap() {
  const banner = document.getElementById("syncBanner");
  return {
    bannerVisible: !!banner && !banner.classList.contains("hidden"),
    bannerText: banner ? JSON.stringify(banner.children.map(c => c.textContent)) : "",
    modalOpen: M.isOpen(),
    dot: !!document.getElementById("syncPendingDot"),
    pendingCard: !!document.getElementById("syncPendingCard"),
    pendingCardFirst: avatarMenu.children[0] && avatarMenu.children[0].id,
    pending: M.getPending(),
    toastText: document.getElementById("syncToast") ?
      document.getElementById("syncToast").children.map(c => c.textContent).join(" ") : "",
    toastRetry: !!document.getElementById("syncToastRetry"),
    confirmed: localStorage.getItem("marubatsu-sync-confirmed-v1:uid1"),
    owner: localStorage.getItem("marubatsu-grade-cache-owner-v1"),
    gradeKeys: Object.keys(JSON.parse(localStorage.getItem("marubatsu-grade-cache-v1") || "{}")),
    calls: calls.slice(),
  };
}
if (scenario === "attached") {
  seed("user:uid1", { "marubatsu-sync-choice-v1:uid1":
    JSON.stringify({ choice: "synced", at: "2026-12-12T11:00:00Z" }) });
} else if (scenario === "other-account") {
  uid = "uid2"; seed("user:uid1", {});
} else if (scenario === "trusted") {
  seed("guest", { "marubatsu-trusted-device-v1:uid1": JSON.stringify({ trusted: true }) });
} else {
  seed("guest", {});
}
eval(fs.readFileSync(process.argv[3], "utf8"));
const M = window.MarubatsuSyncModal;
(async () => {
  let result = {};
  if (scenario === "catalog") {
    window.dispatchEvent(new window.CustomEvent("marubatsu:catalog-updated", { detail: {} }));
    await tick();
    result = snap();
  } else if (scenario === "banner-later-profile") {
    result.res = await M.check();
    result.afterCheck = snap();
    document.getElementById("syncBannerLater").click();
    await tick();
    result.afterLater = snap();
    /* Reload/chuyen tab cung phien: banner van an, pending con. */
    result.res2 = await M.check();
    result.afterRecheck = snap();
    /* Mo lai tu the viec cho trong profile. */
    const p = (async () => {
      document.getElementById("syncPendingOpen").click();
      await tick();
      result.afterOpen = snap();
      result.step1 = {
        merge: !!document.getElementById("syncModalOptionMerge"),
        discard: !!document.getElementById("syncModalOptionDiscard"),
        logout: !!document.getElementById("syncModalLogout"),
        trust: !!document.getElementById("syncModalTrustDevice"),
        summary: document.getElementById("syncModalSummary") ?
          document.getElementById("syncModalSummary").children.map(c => c.textContent) : [],
      };
      document.getElementById("syncModalLater").click();
      await tick();
    })();
    await p;
    result.afterCloseLater = snap();
  } else if (scenario === "merge-trust") {
    await M.check();
    const p = M.openChoices(); await tick();
    /* Cham phuong an o buoc 1 chi chon, chua doi du lieu. */
    document.getElementById("syncModalOptionDiscard").click(); await tick();
    result.afterSelectDiscard = snap();
    document.getElementById("syncModalOptionMerge").click(); await tick();
    document.getElementById("syncModalContinue").click(); await tick();
    result.step2 = {
      trust: !!document.getElementById("syncModalTrustDevice"),
      confirm: !!document.getElementById("syncModalConfirm"),
      callsBeforeConfirm: calls.slice(),
    };
    document.getElementById("syncModalTrustDevice").checked = true;
    document.getElementById("syncModalConfirm").click();
    result.res = await p; await tick();
    result.after = snap();
    result.trusted = localStorage.getItem("marubatsu-trusted-device-v1:uid1");
  } else if (scenario === "discard") {
    await M.check();
    const p = M.openChoices(); await tick();
    document.getElementById("syncModalOptionDiscard").click(); await tick();
    document.getElementById("syncModalContinue").click(); await tick();
    result.step2 = {
      danger: !!document.getElementById("syncModalDanger"),
      trust: !!document.getElementById("syncModalTrustDevice"),
      callsBeforeConfirm: calls.slice(),
      gradeKeysBefore: snap().gradeKeys,
    };
    document.getElementById("syncModalConfirm").click();
    result.res = await p; await tick();
    result.after = snap();
  } else if (scenario === "logout") {
    await M.check();
    const p = M.openChoices(); await tick();
    document.getElementById("syncModalLogout").click();
    result.res = await p; await tick();
    result.after = snap();
  } else if (scenario === "merge-netfail") {
    failPush = true;
    await M.check();
    const p = M.openChoices(); await tick();
    document.getElementById("syncModalContinue").click(); await tick();
    document.getElementById("syncModalConfirm").click();
    await tick(); await tick();
    result.afterFail = snap();
    result.errorShown = !document.getElementById("syncModalError").classList.contains("hidden");
    document.getElementById("syncModalLater").click();
    result.res = await p; await tick();
    result.afterLater = snap();
  } else if (scenario === "discard-netfail") {
    failFull = true;
    await M.check();
    const p = M.openChoices(); await tick();
    document.getElementById("syncModalOptionDiscard").click(); await tick();
    document.getElementById("syncModalContinue").click(); await tick();
    document.getElementById("syncModalConfirm").click();
    await tick(); await tick();
    result.afterFail = snap();
    result.errorShown = !document.getElementById("syncModalError").classList.contains("hidden");
    document.getElementById("syncModalLater").click();
    result.res = await p;
  } else {
    result.res = await M.check();
    await tick();
    result.after = snap();
  }
  console.log(JSON.stringify(result));
})();
"""


def _run(scenario):
    node = shutil.which("node")
    if not node:
        pytest.skip("node khong co")
    harness = ROOT / "tests" / "_sync_banner_harness.js"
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


def test_guest_progress_login_untrusted_shows_banner_not_modal_no_push():
    r = _run("banner-later-profile")
    a = r["afterCheck"]
    assert r["res"]["pending"] is True and r["res"]["count"] == 2
    assert a["bannerVisible"] is True and a["modalOpen"] is False
    assert a["dot"] is True and a["pendingCard"] is True
    assert a["pendingCardFirst"] == "syncPendingCard"
    assert a["calls"] == []  # khong fetch/push truoc xac nhan


def test_later_hides_banner_session_keeps_pending_profile_reopens():
    r = _run("banner-later-profile")
    assert r["afterLater"]["bannerVisible"] is False
    assert r["afterLater"]["pending"]["count"] == 2
    assert r["afterLater"]["dot"] is True
    assert r["afterRecheck"]["bannerVisible"] is False  # cung phien
    assert r["afterRecheck"]["modalOpen"] is False
    assert r["afterOpen"]["modalOpen"] is True
    assert r["step1"]["merge"] and r["step1"]["discard"] and r["step1"]["logout"]
    assert r["step1"]["trust"] is False  # checkbox chi o buoc xac nhan gop
    assert any("2 từ" in s for s in r["step1"]["summary"])
    assert any("Huy" in s for s in r["step1"]["summary"])
    assert r["afterCloseLater"]["pending"]["count"] == 2
    assert r["afterCloseLater"]["calls"] == []


def test_step1_select_only_step2_confirm_merge_trust():
    r = _run("merge-trust")
    assert r["afterSelectDiscard"]["calls"] == []
    assert r["afterSelectDiscard"]["gradeKeys"] == ["w:1", "w:2"]
    assert r["step2"]["trust"] is True and r["step2"]["confirm"] is True
    assert r["step2"]["callsBeforeConfirm"] == []
    assert r["res"]["choice"] == "syncing"  # dong ngay, dong bo ngam
    assert any(c["path"] == "/sync/push" and c["mode"] == "merge"
               for c in r["after"]["calls"])
    assert r["after"]["owner"] == "user:uid1"
    assert r["after"]["pending"] is None
    assert r["after"]["dot"] is False and r["after"]["pendingCard"] is False
    assert json.loads(r["trusted"])["trusted"] is True


def test_discard_red_confirm_replaces_cache():
    r = _run("discard")
    assert r["step2"]["danger"] is True and r["step2"]["trust"] is False
    assert r["step2"]["callsBeforeConfirm"] == []
    assert r["step2"]["gradeKeysBefore"] == ["w:1", "w:2"]
    assert r["res"]["choice"] == "skipped"
    assert r["after"]["gradeKeys"] == ["w:9"]
    assert r["after"]["owner"] == "user:uid1"
    assert r["after"]["pending"] is None


def test_logout_from_modal_no_push_keeps_local():
    r = _run("logout")
    assert r["res"]["choice"] == "logout"
    assert r["after"]["calls"] == []
    assert r["after"]["gradeKeys"] == ["w:1", "w:2"]


def test_attached_owner_newer_local_no_banner_no_request():
    # #588 (Chu tich 09:39 14/12): da gan dung tai khoan thi check()
    # 0 request — khong /sync/full doi chieu, khong tu push ngoai nut
    # Dong bo/timer 5 phut; dong chua day o lai hang doi local.
    r = _run("attached")
    assert r["res"]["reason"] == "already-attached"
    assert r["after"]["bannerVisible"] is False
    assert r["after"]["modalOpen"] is False
    assert r["after"]["pending"] is None
    assert r["after"]["calls"] == []


def test_trusted_device_auto_syncs_no_banner():
    r = _run("trusted")
    assert r["res"]["reason"] == "trusted-auto-sync"
    assert r["after"]["bannerVisible"] is False
    assert r["after"]["pending"] is None


def test_other_account_never_merges_previous_cache():
    r = _run("other-account")
    assert r["res"]["reason"] == "owner-mismatch"
    assert r["after"]["owner"] == "user:uid2"
    assert not any(c["path"] == "/sync/push" for c in r["after"]["calls"])
    assert r["after"]["bannerVisible"] is False


def test_catalog_update_no_banner_no_fetch():
    r = _run("catalog")
    assert r["bannerVisible"] is False
    assert r["modalOpen"] is False
    assert r["calls"] == []


def test_network_fail_merge_keeps_pending_and_data():
    # 21:08 14/12: loi dong bo ngam khong mo lai modal treo; giu du
    # lieu + lua chon da xac nhan, toast loi co nut Thu lai.
    r = _run("merge-netfail")
    assert r["afterFail"]["modalOpen"] is False
    assert r["afterFail"]["toastRetry"] is True
    assert "Chưa đồng bộ · dữ liệu còn" in r["afterFail"]["toastText"]
    assert r["afterFail"]["confirmed"]
    assert r["afterFail"]["gradeKeys"] == ["w:1", "w:2"]
    assert r["afterLater"]["pending"] is None  # da xac nhan, khong hoi lai
    assert r["afterLater"]["gradeKeys"] == ["w:1", "w:2"]


def test_network_fail_discard_keeps_pending_and_data():
    r = _run("discard-netfail")
    assert r["errorShown"] is True
    assert r["afterFail"]["gradeKeys"] == ["w:1", "w:2"]
    assert r["afterFail"]["pending"]["count"] == 2
