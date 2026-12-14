"""Regression hai may lech so sau sync (Chu tich bao 03:20 15/12/2026).

PC cham + Admin xoa tu, dien thoai sync thu cong + reload van so cu:
sync thuong chi push phan thay doi, khong pull progress/state/custom
may khac; catalog delta bo qua du lieu user. Sua: slim push kem
pull_since (watermark updated_at server cua progress), client luon
goi slim ke ca khong co gi push, ap progress/custom/state + force
catalog delta.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.services.sync import ProgressPushItem
from datetime import datetime, timedelta, timezone

from tests.world import USER1, run, seed_basic, utc

ROOT = Path(__file__).resolve().parents[1]


def test_slim_pull_returns_other_device_progress_by_updated_at():
    w = seed_basic()
    # May khac cham tu lau (last_marked cu) nhung moi push len server
    # (updated_at moi): pull theo updated_at phai thay, pull theo
    # last_marked_at se sot vinh vien.
    row = w.progress_row(
        USER1, word=w.w_takai, mastery_level="known",
        last_marked_at=utc(2026, 12, 1),
    )
    # Moc tuong doi gio that: pull_since tuong lai xa bi coi la
    # watermark nhiem doc va heal tu epoch (test_sync_timestamp_clamp).
    now = datetime.now(timezone.utc)
    row.updated_at = now - timedelta(hours=1)
    out = run(w.sync.push(
        user_id=USER1, progress=[], states=[], slim=True,
        pull_since=now - timedelta(hours=2),
    ))
    assert [r.word_id for r in out.progress] == [w.w_takai.id]
    assert out.server_now is not None
    # Watermark sau updated_at: khong tra lai.
    out2 = run(w.sync.push(
        user_id=USER1, progress=[], states=[], slim=True,
        pull_since=now - timedelta(minutes=30),
    ))
    assert out2.progress == []


def test_push_sets_progress_updated_at_server_time():
    w = seed_basic()
    out = run(w.sync.push(
        user_id=USER1,
        progress=[ProgressPushItem(
            word_id=w.w_akarui.id, mastery_level="known",
            last_marked_at=utc(2026, 12, 1),
        )],
        states=[], slim=True, pull_since=utc(2026, 12, 15),
    ))
    assert len(out.progress) == 1
    assert out.progress[0].updated_at is not None
    assert out.progress[0].updated_at > utc(2026, 12, 1)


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
const T_OLD = "2026-12-14T20:00:00Z";
const T_NEW = "2026-12-15T03:00:00Z";
const SERVER_NOW = "2026-12-15T03:20:00Z";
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
let catalogForce = null;
window.MarubatsuCache = {
  loadCatalog: (opts) => { catalogForce = opts; return Promise.resolve({ changed: true }); },
  refreshLazyGroups: () => Promise.resolve(),
};
window.MarubatsuAuth = {
  currentUser: () => Promise.resolve({ id: "uid1" }),
  logout: () => Promise.resolve(),
  api: (path, opts) => {
    calls.push({ path, body: (opts && opts.body) || null });
    return Promise.resolve({
      progress: [
        { word_id: "w-pc", custom_word_id: null, mastery_level: "known",
          last_marked_at: T_NEW, reps: 3, difficulty: 5, stability: 9,
          ever_known: true },
        { word_id: "w-local", custom_word_id: null, mastery_level: "unknown",
          last_marked_at: T_OLD, reps: 0, difficulty: 5, stability: 1,
          ever_known: false },
      ],
      study_states: [{ scope_key: "study", updated_at: T_NEW,
        current_word_id: "w-pc", selected_lesson_ids: ["l1", "l2"],
        checkpoint: { selected_lesson_ids: ["l1", "l2"] } }],
      custom_words: [{ id: "c-new", lesson_id: "l1", written_form: "ねこ",
        reading: "ねこ", meaning: "meo", word_id: null }],
      deleted_custom_word_ids: ["c-gone"],
      versions: null, server_now: SERVER_NOW,
    });
  },
};
// Dien thoai: progress cu, khong co gi chua push, state cu.
store.set("marubatsu-grade-cache-v1", JSON.stringify({
  "w:w-local": { word_id: "w-local", mastery_level: "known",
    last_marked_at: T_NEW, reps: 2, pushed: true },
  "c:c-gone": { custom_word_id: "c-gone", mastery_level: "known",
    last_marked_at: T_OLD, reps: 1, pushed: true },
}));
store.set("marubatsu-study-state-v1",
  JSON.stringify({ word_id: "w-local", updated_at: T_OLD,
    selected_lesson_ids: ["l1"] }));
store.set("marubatsu-grade-cache-owner-v1", "user:uid1");
store.set("marubatsu-custom-cache-v1", JSON.stringify({
  owner: "user:uid1",
  custom_words: [{ id: "c-gone", lesson_id: "l1", written_form: "いぬ",
    reading: "いぬ", meaning: "cho", word_id: null }],
}));
eval(fs.readFileSync(process.argv[2], "utf8"));
const M = window.MarubatsuSyncModal;
(async () => {
  const first = await M.syncNow({ skipCheck: true, notify: false });
  const callsAfterFirst = calls.length;
  const second = await M.syncNow({ skipCheck: true, notify: false });
  console.log(JSON.stringify({
    first, second, calls, callsAfterFirst, catalogForce,
    cache: JSON.parse(store.get("marubatsu-grade-cache-v1")),
    state: JSON.parse(store.get("marubatsu-study-state-v1")),
    custom: JSON.parse(store.get("marubatsu-custom-cache-v1")),
    watermark: store.get("marubatsu-progress-pull-at-v1:uid1") || null,
  }));
})();
"""


def test_client_sync_empty_push_still_pulls_other_device():
    node = shutil.which("node")
    if not node:
        pytest.skip("node khong co")
    harness = ROOT / "tests" / "_sync_pull_harness.js"
    harness.write_text(HARNESS, encoding="utf-8")
    try:
        out = subprocess.run(
            [node, str(harness), str(ROOT / "frontend/assets/sync-modal.js")],
            capture_output=True, text=True, timeout=30)
    finally:
        harness.unlink(missing_ok=True)
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    # Khong co gi push van goi slim 1 lan de pull; lan hai pull_since
    # = server_now lan mot (watermark), khong tai lai tu dau.
    assert r["callsAfterFirst"] == 1
    assert r["calls"][0]["path"] == "/sync/push?slim=1"
    assert r["calls"][0]["body"]["progress"] == []
    assert r["calls"][0]["body"]["pull_since"] == "1970-01-01T00:00:00Z"
    assert len(r["calls"]) == 2
    assert r["calls"][1]["body"]["pull_since"] == "2026-12-15T03:20:00Z"
    assert r["watermark"] == "2026-12-15T03:20:00Z"
    # Progress may khac vao cache; local moi hon khong bi ghi de;
    # custom xoa tren server thi bo khoi cache + grade.
    assert r["cache"]["w:w-pc"]["mastery_level"] == "known"
    assert r["cache"]["w:w-local"]["mastery_level"] == "known"
    assert "c:c-gone" not in r["cache"]
    assert [c["id"] for c in r["custom"]["custom_words"]] == ["c-new"]
    # State may khac moi hon thang.
    assert r["state"]["selected_lesson_ids"] == ["l1", "l2"]
    # Catalog bi force kiem delta (tu Admin xoa khong con lech).
    assert r["catalogForce"]["forceCheck"] is True
    assert r["catalogForce"]["authed"] is True
