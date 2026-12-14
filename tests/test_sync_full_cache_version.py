"""Regression: vao trang tu vung khong GET /sync/full moi lan.

Chu tich bao 09:39 14/12/2026: da dang nhap vao trang tu vung van
GET /sync/full moi lan, khong thay cache. Nguyen nhan:

1. sync-modal check(): co lua chon dong bo (flag) khong duoc cap
   nhat sau khi cham/sync thuong -> hasNewLocalDataSince luon dung
   -> moi lan mo trang tai /sync/full de doi chieu, ke ca da sync.
2. Study restoreOnOpen(): check() khong tai full thi restore tu
   tai /sync/full moi lan vao Hoc de lay progress/custom/state.
3. Lookup warm: tai lai /custom-words moi lan du da co cache;
   chua co progress cache thi tai /sync/full.

Chot giu nguyen: version khong doi -> 0 /sync/full, 0 delta;
version doi -> chi 1 delta (tu vung + row quan he trong delta);
push chi dong chua day (nut Dong bo/timer 5 phut); thao tac hoc/
chuyen tab khong goi version/sync. Full chi con cho cold that:
chua co cache catalog, cache lech count (sua chua), tai khoan
khac tren may chung, modal chua gan tai khoan, dang nhap lan dau
chua co du lieu user local nao.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _node(script, *args):
    node = shutil.which("node")
    if not node:
        pytest.skip("node khong co")
    out = subprocess.run([node, "-e", script, *args],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    return out.stdout


SYNC_MODAL_HARNESS = r"""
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
  click() { (this._handlers.click || []).forEach(f => f()); }
}
const store = new Map();
const calls = [];
global.window = global;
window.top = window;
window.localStorage = {
  getItem: k => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: k => store.delete(k),
};
window.location = { port: "", protocol: "http:", hostname: "localhost" };
window.CustomEvent = class { constructor(n, o) { this.type = n; this.detail = o && o.detail; } };
window.addEventListener = () => {};
window.dispatchEvent = () => true;
global.document = {
  createElement: t => new El(t),
  body: new El("body"),
  createEvent: () => ({ initEvent() {} }),
};
// Da gan tai khoan uid1, da chon dong bo hom qua, hom nay cham tiep:
// 1 dong da day (pushed=true), 1 dong chua day (pushed=false).
store.set("marubatsu-grade-cache-v1", JSON.stringify({
  "w:1": { word_id: "1", mastery_level: "known",
           last_marked_at: "2026-12-14T08:00:00Z", reps: 2, pushed: true },
  "w:2": { word_id: "2", mastery_level: "half",
           last_marked_at: "2026-12-14T09:00:00Z", reps: 1, pushed: false },
}));
store.set("marubatsu-study-state-v1",
  JSON.stringify({ word_id: "2", updated_at: "2026-12-14T09:00:00Z" }));
store.set("marubatsu-grade-cache-owner-v1", "user:uid1");
store.set("marubatsu-sync-choice-v1:uid1",
  JSON.stringify({ choice: "synced", at: "2026-12-13T10:00:00Z" }));
store.set("marubatsu-state-pushed-at-v1:uid1", "2026-12-14T09:00:00Z");
window.MarubatsuAuth = {
  currentUser: () => Promise.resolve({ id: "uid1" }),
  logout: () => Promise.resolve(),
  api: (path, opts) => {
    calls.push({ path, method: (opts && opts.method) || "GET",
                 progress: opts && opts.body && opts.body.progress
                   ? opts.body.progress.length : null });
    if (path.startsWith("/sync/push")) {
      return Promise.resolve({ progress: [], study_states: [] });
    }
    return Promise.resolve({ progress: [], study_states: [] });
  },
};
eval(fs.readFileSync(process.argv[1], "utf8"));
const M = window.MarubatsuSyncModal;
(async () => {
  // Vao trang tu vung lan 1 + lan 2 (auth.js check + Study check):
  const r1 = await M.check();
  const r2 = await M.check();
  if (r1.shown || r2.shown) throw new Error("khong duoc mo modal " + JSON.stringify([r1, r2]));
  if (calls.length !== 0)
    throw new Error("check da gan tai khoan phai 0 request: " + JSON.stringify(calls));
  // Nut Dong bo: chi push dong chua day, khong check/full truoc.
  const r3 = await M.syncNow({ notify: false });
  const full = calls.filter(c => c.path.startsWith("/sync/full"));
  const push = calls.filter(c => c.path.startsWith("/sync/push"));
  if (full.length !== 0) throw new Error("syncNow tai full: " + JSON.stringify(calls));
  if (push.length !== 1 || push[0].progress !== 1)
    throw new Error("push phai dung 1 dong chua day: " + JSON.stringify(calls));
  // Sau sync, vao lai trang: van 0 request moi.
  const before = calls.length;
  const r4 = await M.check();
  if (r4.shown || calls.length !== before)
    throw new Error("check sau sync phai 0 request: " + JSON.stringify(calls));
  console.log("OK", JSON.stringify(calls));
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_attached_account_check_and_sync_never_fetch_full():
    out = _node(SYNC_MODAL_HARNESS,
                str(ROOT / "frontend/assets/sync-modal.js"))
    assert "OK" in out


OFFLINE_HARNESS = r"""
const fs = require('fs');
const store = {};
global.window = global;
global.document = { querySelectorAll: () => [], addEventListener: () => {} };
global.localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); },
  removeItem: k => { delete store[k]; },
};
global.CustomEvent = class { constructor(n, o) { this.type = n; this.detail = o && o.detail; } };
global.dispatchEvent = () => true;
window.dispatchEvent = global.dispatchEvent;
window.addEventListener = () => {};
global.navigator = {};
global.location = { port: '', hostname: 'localhost' };
window.location = global.location;
window.MarubatsuAuth = { getAccessToken: () => Promise.resolve('tok') };

let remoteVersion = 'cv1';
let deltaFails = false;
let word = { id: 'w1', lesson_id: 'l1', written_form: '彼女',
             reading: 'かのじょ', meaning: 'co ay' };
const counts = {};
const resp = data => ({ ok: true, status: 200,
  headers: { get: () => null }, json: () => Promise.resolve(data) });
const versions = cv => ({
  catalog_version: cv,
  courses: { version: 'c1', count: 1 },
  lessons: { version: 'l1v', count: 1 },
  words: { version: cv, count: 1 },
  occurrences: { version: 'o1', count: 1 },
  grammar_points: { version: 'g1', count: 1 },
  kanji: { version: 'k1', count: 0 },
  foundations: { version: 'f1', count: 0 },
  written_characters: { version: 'wc1', count: 0 },
});
global.fetch = url => {
  const path = String(url);
  counts[path] = (counts[path] || 0) + 1;
  if (path === '/sync/version') return Promise.resolve(resp(versions(remoteVersion)));
  if (path === '/sync/full') return Promise.resolve(resp({
    courses: [{ id: 'c1' }], lessons: [{ id: 'l1', course_id: 'c1' }],
    words: [word], grammar_points: [{ id: 'g1' }],
    occurrences: [{ id: 'o1', word_id: 'w1', lesson_id: 'l1' }],
    custom_words: [], progress: [], study_states: [],
    versions: versions('cv1'),
  }));
  if (path.startsWith('/sync/delta')) {
    if (deltaFails) return Promise.resolve({ ok: false, status: 500,
      headers: { get: () => null }, json: () => Promise.resolve({}) });
    return Promise.resolve(resp({
      words: [word], grammar_points: [], occurrences: null,
      courses: [], lessons: [], deleted_word_ids: [],
      deleted_grammar_point_ids: [], custom_words: [], progress: [],
      study_states: [], versions: versions(remoteVersion),
    }));
  }
  return Promise.reject(new Error('unexpected fetch ' + path));
};
const count = prefix => Object.keys(counts)
  .filter(k => k.startsWith(prefix)).reduce((a, k) => a + counts[k], 0);

eval(fs.readFileSync(process.argv[1], 'utf8'));
(async () => {
  const C = MarubatsuCache;
  // Cold da dang nhap: dung 1 /sync/full.
  let r = await C.loadCatalog({ authed: true });
  if (count('/sync/full') !== 1) throw new Error('cold ' + JSON.stringify(counts));
  // Warm version khong doi (forceCheck = diem kiem tra da chot):
  // 0 full, 0 delta, dung cache.
  r = await C.loadCatalog({ authed: true, forceCheck: true });
  if (!r.fromCache || r.changed || count('/sync/full') !== 1
      || count('/sync/delta') !== 0)
    throw new Error('warm same version ' + JSON.stringify(counts));
  // Version doi: dung 1 delta, 0 full them, tu cap nhat.
  word = { id: 'w1', lesson_id: 'l1', written_form: '彼女',
           reading: 'かのじょ', meaning: 'nghia moi' };
  remoteVersion = 'cv2';
  r = await C.loadCatalog({ authed: true, forceCheck: true });
  if (!r.changed || r.groups.words[0].meaning !== 'nghia moi'
      || count('/sync/delta') !== 1 || count('/sync/full') !== 1)
    throw new Error('delta cv2 ' + JSON.stringify(counts));
  // Delta loi: giu cache cu, KHONG roi ve full (thu delta lan sau).
  remoteVersion = 'cv3';
  deltaFails = true;
  r = await C.loadCatalog({ authed: true, forceCheck: true });
  if (r.groups.words[0].meaning !== 'nghia moi'
      || count('/sync/full') !== 1)
    throw new Error('delta loi khong duoc full ' + JSON.stringify(counts));
  console.log('OK', JSON.stringify(counts));
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_authed_catalog_version_delta_never_refetches_full():
    out = _node(OFFLINE_HARNESS,
                str(ROOT / "frontend/assets/offline-data.js"))
    assert "OK" in out


def test_study_and_lookup_restore_use_local_user_cache():
    study = (ROOT / "frontend/src/content/study/index.html").read_text(
        encoding="utf-8")
    lookup = (ROOT / "frontend/src/content/lookup/index.html").read_text(
        encoding="utf-8")
    # Study: restore khong tu tai full khi da co cache user local;
    # tu tao doc cache dung chung, thieu moi tai nhe /custom-words.
    restore = study.split("function restoreOnOpen()", 1)[1]
    restore = restore.split("function refreshCustomWordsCache()", 1)[0]
    assert "readCustomWordsCache()" in restore
    assert "coldUserPull" in restore
    # Deep link tu tao: tai nhe /custom-words, khong /sync/full.
    refresh = study.split("function refreshCustomWordsCache()", 1)[1]
    refresh = refresh.split("/* =====================================================================", 1)[0]
    assert "/custom-words" in refresh
    assert "/sync/full" not in refresh
    # Lookup warm: custom cache co san thi khong tai lai; progress
    # suy tu gradeCache local truoc khi nghi toi full cold.
    load_user = lookup.split("function loadUserParts(res, preCustom){", 1)[1]
    load_user = load_user.split("/* Duong cu", 1)[0]
    assert "readCustomCache()" in load_user
    assert "progressFromGradeCache()" in load_user
