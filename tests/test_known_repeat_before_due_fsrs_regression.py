"""Client exact-sequence luat moi: truoc han applyToCache no-op
(null, cache nguyen), rollback ve chua cham/den han anchor."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def _run_js(body):
    script = """
global.window = global;
require('./frontend/assets/fsrs-grade.js');
const G = window.MarubatsuGrade;
const DAY = 86400000;
const t0 = Date.parse('2026-12-15T06:00:00Z');
""" + body
    out = subprocess.run(["node", "-e", script], cwd=ROOT, check=True,
                         capture_output=True, text=True)
    return json.loads(out.stdout)


def test_new_word_repeated_known_same_session_does_not_extend_schedule():
    rows = _run_js("""
let cache = {}; const rows = [];
for (let i = 0; i < 6; i++) {
  const e = G.applyToCache(cache, {kind:'kho', id:'mikka'},
    'Đã thuộc', 'study_card', t0 + i * 60000);
  rows.push(e ? {reps:e.reps, last:e.last_marked_at,
    event:e.client_event_id} : null);
}
console.log(JSON.stringify({rows, cache}));
""")
    assert rows["rows"][0]["reps"] == 1
    assert rows["rows"][1:] == [None] * 5
    assert rows["cache"]["w:mikka"]["last_marked_at"] == rows["rows"][0]["last"]


def test_due_review_then_repeat_known_modal_does_not_extend_schedule():
    out = _run_js("""
let cache = {'w:x': {mastery_level:'known', ever_known:true, reps:2,
  difficulty:5, stability:10, last_marked_at:new Date(t0).toISOString(),
  client_event_id:'old', prev_snapshot:null}};
const due = G.applyToCache(cache, {kind:'kho', id:'x'},
  'Đã thuộc', 'lookup_mini_modal', t0 + 12 * DAY);
const repeat = G.applyToCache(cache, {kind:'kho', id:'x'},
  'Quên', 'lookup_mini_modal', t0 + 12 * DAY + 60000);
const rb = G.rollbackCache(cache, {kind:'kho', id:'x'});
console.log(JSON.stringify({due, repeat, rb,
  after: cache['w:x'] || null}));
""")
    # Anchor due ngay 10 du bam ngay 12; truoc han moi null.
    assert out["due"]["last_marked_at"] == "2026-12-25T06:00:00.000Z"
    assert out["due"]["anchor_at"] == out["due"]["last_marked_at"]
    assert out["repeat"] is None
    assert out["after"]["mastery_level"] == "known"
    assert out["after"]["reps"] == 2
    assert out["rb"]["expected_client_event_id"] == out["due"]["client_event_id"]


def test_forgot_and_not_yet_known_good_still_reschedule():
    out = _run_js("""
let cache = {};
const first = G.applyToCache(cache, {kind:'kho', id:'a'},
  'Đã thuộc', 'study_card', t0);
const blocked = G.applyToCache(cache, {kind:'kho', id:'a'},
  'Quên', 'study_card', t0 + 60000);
const rb = G.rollbackCache(cache, {kind:'kho', id:'a'});
const again = G.applyToCache(cache, {kind:'kho', id:'a'},
  'Chưa thuộc', 'study_card', t0 + 120000);
console.log(JSON.stringify({first, blocked, rb, again}));
""")
    assert out["blocked"] is None
    assert out["rb"]["entry"] is None  # ve chua cham
    assert out["again"]["mastery_level"] == "unknown"


def test_regression_wired_into_ci():
    assert "tests/test_known_repeat_before_due_fsrs_regression.py" in CI
    assert "tests/test_grade_before_due_rollback.py" in CI
