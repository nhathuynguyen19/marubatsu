"""Regression bug 08:30 16/12/2026: trang Hoc hien gan 0 du server con
du progress (anh Chu tich: Da thuoc 2, toan bo 0-1-0-2, tong 4225).

Exact-sequence du lieu gia:
1. Cache local bi xoa/rong sau dang xuat may chua tin cay nhung
   studyState/custom cache con -> restore/check coi la da co du lieu
   local, khong keo progress server.
2. Cache con it muc (3 muc nhu anh), watermark pull da moi -> sync
   chi pull phan moi hon watermark, phan cu mat local khong quay lai.

Sua: slim sync tra progress_total; client thay local it hon server
thi pull epoch mot lan de heal; gradeCache rong + owner dung tai
khoan + chua co pull watermark thi heal khi check; dang xuat/doi
tai khoan xoa them custom/sidebar/pull watermark cua tai khoan cu.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests.world import USER1, run, seed_basic, utc

ROOT = Path(__file__).resolve().parents[1]


def test_slim_pull_reports_progress_total_even_when_delta_empty():
    w = seed_basic()
    w.progress_row(USER1, word=w.w_takai, mastery_level="known",
                   last_marked_at=utc(2026, 12, 1))
    w.progress_row(USER1, word=w.w_akarui, mastery_level="half",
                   last_marked_at=utc(2026, 12, 1))
    now = datetime.now(timezone.utc)
    out = run(w.sync.push(
        user_id=USER1, progress=[], states=[], slim=True,
        pull_since=now - timedelta(minutes=30),
    ))
    assert out.progress == []
    assert out.progress_total == 2


HARNESS = r"""
const fs = require("fs");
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
const T = "2026-12-15T03:00:00Z";
const SERVER_NOW = "2026-12-16T01:30:00Z";
const EPOCH = "1970-01-01T00:00:00Z";
global.window = global;
window.top = window;
window.localStorage = localStorage;
window.location = { port: "", protocol: "http:", hostname: "localhost" };
window.CustomEvent = class { constructor(n, o) { this.type = n; this.detail = o && o.detail; } };
window.addEventListener = (n, f) => { (listeners[n] = listeners[n] || []).push(f); };
window.dispatchEvent = ev => { (listeners[ev.type] || []).forEach(f => f(ev)); return true; };
global.document = {
  createElement: t => new El(t),
  body: new El("body"),
  createEvent: () => ({ initEvent() {} }),
};
window.MarubatsuCache = {
  loadCatalog: () => Promise.resolve({ changed: false }),
  refreshLazyGroups: () => Promise.resolve(),
};
const serverRows = [1, 2, 3, 4, 5].map(i => ({
  word_id: "w" + i, custom_word_id: null,
  mastery_level: i <= 2 ? "known" : (i === 3 ? "forgotten" : "unknown"),
  last_marked_at: T, reps: 1, difficulty: 5, stability: 2,
  ever_known: i <= 2,
}));
window.MarubatsuAuth = {
  currentUser: () => Promise.resolve({ id: "uid1" }),
  logout: () => Promise.resolve(),
  api: (path, opts) => {
    const body = (opts && opts.body) || {};
    calls.push({ path, pull_since: body.pull_since || null,
                 progress: (body.progress || []).length });
    const heal = body.pull_since === EPOCH;
    return Promise.resolve({
      progress: heal ? serverRows : [],
      progress_total: serverRows.length,
      study_states: [], custom_words: [], deleted_custom_word_ids: [],
      versions: null, server_now: SERVER_NOW,
    });
  },
};
// Anh Chu tich thu nho: local con 3 muc (2 known + 1 forgotten),
// watermark da moi nen pull thuong tra rong.
store.set("marubatsu-grade-cache-v1", JSON.stringify({
  "w:w1": { word_id: "w1", mastery_level: "known", last_marked_at: T, pushed: true },
  "w:w2": { word_id: "w2", mastery_level: "known", last_marked_at: T, pushed: true },
  "w:w3": { word_id: "w3", mastery_level: "forgotten", last_marked_at: T, pushed: true },
}));
store.set("marubatsu-study-state-v1",
  JSON.stringify({ word_id: "w1", updated_at: T, selected_lesson_ids: ["l1"] }));
store.set("marubatsu-grade-cache-owner-v1", "user:uid1");
store.set("marubatsu-progress-pull-at-v1:uid1", "2026-12-16T01:00:00Z");
eval(fs.readFileSync(process.argv[2], "utf8"));
const M = window.MarubatsuSyncModal;
(async () => {
  await M.syncNow({ skipCheck: true, notify: false });
  const afterHeal = calls.length;
  const cacheAfterHeal = JSON.parse(store.get("marubatsu-grade-cache-v1"));
  await M.syncNow({ skipCheck: true, notify: false });
  // Cache rong nhung state/custom con, watermark da xoa luc dang xuat:
  // check() phai heal, khong coi state/custom la du progress.
  store.set("marubatsu-grade-cache-v1", "{}");
  store.delete("marubatsu-progress-pull-at-v1:uid1");
  store.delete("marubatsu-progress-heal-v1:uid1");
  store.set("marubatsu-custom-cache-v1", JSON.stringify({
    owner: "user:uid1", custom_words: [],
  }));
  const beforeCheck = calls.length;
  const checkRes = await M.check({ force: true });
  console.log(JSON.stringify({
    calls, afterHeal, beforeCheck, checkRes,
    cacheAfterHealKeys: Object.keys(cacheAfterHeal).sort(),
    cacheFinalKeys: Object.keys(
      JSON.parse(store.get("marubatsu-grade-cache-v1"))).sort(),
  }));
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_client_heals_truncated_and_empty_grade_cache():
    node = shutil.which("node")
    if not node:
        pytest.skip("node khong co")
    harness = ROOT / "tests" / "_progress_zero_harness.js"
    harness.write_text(HARNESS, encoding="utf-8")
    try:
        out = subprocess.run(
            [node, str(harness), str(ROOT / "frontend/assets/sync-modal.js")],
            capture_output=True, text=True, timeout=30)
    finally:
        harness.unlink(missing_ok=True)
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    # Sync dau: pull watermark tra rong nhung total 5 > local 3 ->
    # heal epoch dung 1 lan, cache du 5 muc server.
    assert r["afterHeal"] == 2, r
    assert r["calls"][0]["pull_since"] == "2026-12-16T01:00:00Z"
    assert r["calls"][1]["pull_since"] == "1970-01-01T00:00:00Z"
    assert r["cacheAfterHealKeys"] == ["w:w1", "w:w2", "w:w3", "w:w4", "w:w5"]
    # Sync sau total khop local: khong heal epoch lai.
    assert r["calls"][2]["pull_since"] == "2026-12-16T01:30:00Z"
    # Cache rong + state/custom con: check heal epoch, cache du lai.
    assert r["calls"][r["beforeCheck"]]["pull_since"] == "1970-01-01T00:00:00Z"
    assert r["cacheFinalKeys"] == ["w:w1", "w:w2", "w:w3", "w:w4", "w:w5"]


def test_logout_and_account_switch_clear_heal_caches():
    auth = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")
    # Dang xuat/doi tai khoan phai xoa custom/sidebar/pull watermark
    # cua tai khoan cu, neu khong restore tuong da co du lieu local.
    assert "marubatsu-custom-cache-v1" in auth
    assert "marubatsu-sidebar-stats" in auth
    assert "marubatsu-progress-pull-at-v1:" in auth
