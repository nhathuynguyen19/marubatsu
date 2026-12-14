"""Regression push chi thay doi + response slim (Chu tich duyet 13/12).

Dung trinh tu: cache 3 dong (1 chua pushed) + state moi hon moc da
sync -> bam Dong bo: body dung 1 dong progress + 1 state, xin
?slim=1; bam lai khi khong co gi moi: 0 request. Merge lan dau
(may tin cay/modal) van gui toan bo. Backend slim chi tra phan da
gop (khong catalog), custom_words da anh xa, diem ranking dung mot
lan; khong slim van FullCatalog nhu cu cho client cu.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks

from app.routers.sync import push_progress
from app.schemas import SyncPushIn
from app.services.sync import (
    CustomWordPushItem,
    ProgressPushItem,
    PushSlim,
    StatePushItem,
)
from tests.world import USER1, run, seed_basic, utc

ROOT = Path(__file__).resolve().parents[1]


def _prog(word, **kw):
    return ProgressPushItem(
        word_id=word.id,
        mastery_level=kw.pop("mastery", "known"),
        last_marked_at=kw.pop("marked", utc(2026, 12, 13)),
        **kw,
    )


def test_slim_push_only_merged_rows_no_catalog():
    w = seed_basic()
    # Dong cu tren server khong nam trong lo day -> khong tra ve.
    w.progress_row(
        USER1, word=w.w_takai, mastery_level="known",
        last_marked_at=utc(2026, 12, 1),
    )
    out = run(w.sync.push(
        user_id=USER1,
        progress=[_prog(w.w_akarui)],
        states=[StatePushItem(
            scope_key="study", checkpoint={"word_index": 1},
            updated_at=utc(2026, 12, 13),
        )],
        slim=True,
    ))
    assert isinstance(out, PushSlim)
    assert [r.word_id for r in out.progress] == [w.w_akarui.id]
    assert [s.scope_key for s in out.study_states] == ["study"]
    assert out.custom_words == []
    assert out.versions is not None
    assert not hasattr(out, "words") and not hasattr(out, "courses")


def test_slim_push_custom_word_mapped():
    w = seed_basic()
    client_id = uuid4()
    out = run(w.sync.push(
        user_id=USER1,
        progress=[ProgressPushItem(
            custom_word_id=client_id, mastery_level="known",
            last_marked_at=utc(2026, 12, 13),
        )],
        states=[],
        custom_words=[CustomWordPushItem(
            client_id=client_id, lesson_id=w.lesson_a1_l1.id,
            written_form="ねこ", reading="ねこ", meaning="meo",
        )],
        slim=True,
    ))
    assert len(out.custom_words) == 1
    assert out.custom_words[0].written_form == "ねこ"
    assert out.custom_words[0].id != client_id
    assert out.progress[0].custom_word_id == out.custom_words[0].id


def test_slim_push_ranking_award_exactly_once():
    w = seed_basic()
    calls = []

    class StubRecorder:
        async def record_grade(self, **kw):
            calls.append(kw)
            return 10

    w.sync._ranking = StubRecorder()
    item = _prog(
        w.w_akarui, reps=1, ever_known=True,
        grade="good", client_event_id="evt-delta-1",
    )
    run(w.sync.push(user_id=USER1, progress=[item], states=[], slim=True))
    # Day lai cung moc (client gui lai khi chua chac): khong nhan doi.
    run(w.sync.push(user_id=USER1, progress=[item], states=[], slim=True))
    assert len(calls) == 1


def test_default_push_still_full_catalog_for_old_client():
    w = seed_basic()
    out = run(w.sync.push(
        user_id=USER1, progress=[_prog(w.w_akarui)], states=[],
    ))
    assert len(out.words) > 0 and len(out.courses) > 0
    assert len(out.progress) == 1


def test_router_slim_response_has_no_catalog_keys():
    w = seed_basic()
    body = SyncPushIn(progress=[{
        "word_id": str(w.w_akarui.id), "mastery_level": "known",
        "last_marked_at": "2026-12-13T10:00:00Z", "reps": 1,
        "ever_known": True,
    }], states=[{
        "scope_key": "study", "checkpoint": {"word_index": 2},
        "updated_at": "2026-12-13T10:00:00Z",
    }])
    resp = run(push_progress(
        body, BackgroundTasks(), slim=True,
        user=SimpleNamespace(id=USER1), service=w.sync, _slot=None,
    ))
    data = json.loads(resp.body)
    assert set(data) <= {
        "progress", "study_states", "custom_words", "versions",
        "deleted_custom_word_ids", "server_now",
    }
    assert len(data["progress"]) == 1
    assert data["progress"][0]["word_id"] == str(w.w_akarui.id)
    assert len(data["study_states"]) == 1
    assert data["versions"]["catalog_version"]
    # Payload gon: khong catalog thi chi vai tram byte, khong ~0,5MB.
    assert len(resp.body) < 5000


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
const T1 = "2026-12-13T09:00:00Z", T2 = "2026-12-13T10:00:00Z";
const grade = {
  "w:1": { word_id: "1", mastery_level: "known", last_marked_at: T1, reps: 1, pushed: true },
  "w:2": { word_id: "2", mastery_level: "unknown", last_marked_at: T2, reps: 0,
           grade: "again", client_event_id: "evt-2", pushed: false },
  "w:3": { word_id: "3", mastery_level: "known", last_marked_at: T1, reps: 2, pushed: true },
};
const slimResp = { progress: [{ word_id: "2", mastery_level: "unknown",
    last_marked_at: T2, reps: 0, ever_known: false }],
  study_states: [{ scope_key: "study", updated_at: T2, checkpoint: {} }],
  custom_words: [], versions: null };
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
window.MarubatsuAuth = {
  currentUser: () => Promise.resolve({ id: "uid1" }),
  logout: () => Promise.resolve(),
  api: (path, opts) => {
    calls.push({ path, method: (opts && opts.method) || "GET",
                 body: (opts && opts.body) || null });
    if (path.indexOf("/sync/push") === 0) {
      return Promise.resolve(JSON.parse(JSON.stringify(slimResp)));
    }
    return Promise.resolve({});
  },
};
store.set("marubatsu-grade-cache-v1", JSON.stringify(grade));
store.set("marubatsu-study-state-v1",
  JSON.stringify({ word_id: "2", updated_at: T2 }));
if (scenario === "delta") {
  store.set("marubatsu-grade-cache-owner-v1", "user:uid1");
  store.set("marubatsu-state-pushed-at-v1:uid1", T1);
} else if (scenario === "merge-all") {
  store.set("marubatsu-grade-cache-owner-v1", "guest");
  store.set("marubatsu-trusted-device-v1:uid1",
    JSON.stringify({ trusted: true }));
  store.set("marubatsu-state-pushed-at-v1:uid1", T2);
}
eval(fs.readFileSync(process.argv[3], "utf8"));
const M = window.MarubatsuSyncModal;
(async () => {
  let result = {};
  if (scenario === "delta") {
    result.first = await M.syncNow({ skipCheck: true, notify: false });
    result.callsAfterFirst = calls.length;
    result.second = await M.syncNow({ skipCheck: true, notify: false });
    result.calls = calls;
    result.marker = store.get("marubatsu-state-pushed-at-v1:uid1") || null;
    result.cache = JSON.parse(store.get("marubatsu-grade-cache-v1"));
  } else {
    result.res = await M.check();
    result.calls = calls;
  }
  console.log(JSON.stringify(result));
})();
"""


def _run_js(scenario):
    node = shutil.which("node")
    if not node:
        pytest.skip("node khong co")
    harness = ROOT / "tests" / "_push_delta_harness.js"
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


def test_client_delta_push_one_row_then_pull_only_request():
    r = _run_js("delta")
    assert r["callsAfterFirst"] == 1
    call = r["calls"][0]
    assert call["path"] == "/sync/push?slim=1"
    # Cache 3 dong, chi 1 dong chua pushed duoc gui.
    assert [p["word_id"] for p in call["body"]["progress"]] == ["2"]
    assert call["body"]["progress"][0]["client_event_id"] == "evt-2"
    # State moi hon moc da sync -> gui 1 state.
    assert len(call["body"]["states"]) == 1
    assert r["first"]["pushed"] == 1
    # Bam Dong bo lai khi khong co gi moi: van 1 request slim de
    # pull may khac (15/12 lech so hai may), body push rong.
    assert len(r["calls"]) == 2
    assert r["calls"][1]["body"]["progress"] == []
    assert r["calls"][1]["body"]["states"] == []
    assert r["calls"][1]["body"]["pull_since"]
    assert r["second"]["pushed"] == 0
    assert r["cache"]["w:2"]["pushed"] is True
    assert r["marker"] == "2026-12-13T10:00:00Z"


def test_client_merge_first_login_still_sends_everything():
    r = _run_js("merge-all")
    pushes = [c for c in r["calls"] if c["path"].startswith("/sync/push")]
    assert len(pushes) == 1
    # Merge lan dau: gui du 3 dong ke ca da pushed + state du moc bang.
    assert len(pushes[0]["body"]["progress"]) == 3
    assert len(pushes[0]["body"]["states"]) == 1
    assert pushes[0]["body"]["mode"] == "merge"
    # Merge khong xin slim: can full de thay cache.
    assert pushes[0]["path"] == "/sync/push"
