"""Bug 13:21 15/12/2026: chấm Thuộc lặp trước hạn kéo dài lịch ôn.

Exact-sequence dùng chung Học/modal qua MarubatsuGrade.applyToCache:
từ mới chấm Thuộc rồi lặp cùng buổi, và từ đến hạn ôn Thuộc rồi lặp
ngay, đều không được đổi reps/difficulty/stability/last_marked_at/due.
Sự kiện lặp vẫn có client_event_id mới để giữ lịch sử, nhưng progress
không mới hơn bản đã sync nên sync không nhân đôi FSRS/ranking.
Luật 16/12: mọi mức trước hạn bị chặn hẳn; rollback lần gần nhất mới chấm lại được. Chấm đúng hạn vẫn là một lần ôn thật.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def _run_js(body: str):
    script = """
global.window = global;
require('./frontend/assets/fsrs-grade.js');
const G = window.MarubatsuGrade;
const DAY = 86400000;
const t0 = Date.parse('2026-12-15T06:00:00Z');
const snap = e => e && e.blocked ? {blocked:true, due_at:e.due_at} : ({
  mastery: e.mastery_level, reps: e.reps,
  difficulty: e.difficulty, stability: e.stability,
  interval: G.fsrsInterval(e.stability),
  last: e.last_marked_at, event: e.client_event_id,
  source: e.source, unchanged: !!e.schedule_unchanged,
});
""" + body
    out = subprocess.run(
        ["node", "-e", script], cwd=ROOT, check=True,
        capture_output=True, text=True,
    )
    return json.loads(out.stdout)


def test_new_word_repeated_known_same_session_does_not_extend_schedule():
    rows = _run_js("""
let cache = {}; const rows = [];
for (let i = 0; i < 6; i++) {
  rows.push(snap(G.applyToCache(cache, {kind:'kho', id:'mikka'},
    'Đã thuộc', 'study_card', t0 + i * 60000)));
}
console.log(JSON.stringify(rows));
""")
    first = rows[0]
    assert first["reps"] == 1 and first["interval"] == 3
    assert first["unchanged"] is False
    # Luật 16/12: chấm lặp trước hạn bị chặn hẳn, không ghi cache/lịch sử.
    for row in rows[1:]:
        assert row["blocked"] is True and row["due_at"]


def test_due_review_then_repeat_known_modal_does_not_extend_schedule():
    rows = _run_js("""
let cache = {'w:x': {mastery_level:'known', ever_known:true, reps:2,
  difficulty:5, stability:10, last_marked_at:new Date(t0).toISOString()}};
const rows = [];
for (const offset of [10, 10.01, 10.02, 20]) {
  rows.push(snap(G.applyToCache(cache, {kind:'kho', id:'x'},
    'Đã thuộc', 'lookup_mini_modal', t0 + offset * DAY)));
}
console.log(JSON.stringify(rows));
""")
    due_review, repeat1, repeat2, early = rows
    assert due_review["reps"] == 3  # ôn đúng hạn thật: +1
    assert due_review["stability"] > 10
    assert due_review["unchanged"] is False
    for row in (repeat1, repeat2, early):
        assert row["blocked"] is True and row["due_at"]


def test_forgot_and_not_yet_known_good_still_reschedule():
    rows = _run_js("""
let cache = {};
const seq = [];
seq.push(snap(G.applyToCache(cache, {kind:'kho', id:'a'},
  'Chưa thuộc', 'study_card', t0)));
seq.push(snap(G.applyToCache(cache, {kind:'kho', id:'a'},
  'Đã thuộc', 'study_card', t0 + 60000)));
seq.push(snap(G.applyToCache(cache, {kind:'kho', id:'a'},
  'Quên', 'study_card', t0 + 120000)));
seq.push(snap(G.applyToCache(cache, {kind:'kho', id:'a'},
  'Đã thuộc', 'study_card', t0 + 180000)));
const rb = G.rollbackCache(cache, {kind:'kho', id:'a'});
seq.push({rolledBack: !!rb, restored: rb ? rb.restored : 'none'});
seq.push(snap(G.applyToCache(cache, {kind:'kho', id:'a'},
  'Đã thuộc', 'study_card', t0 + 240000)));
console.log(JSON.stringify(seq));
""")
    unknown, known, forgotten, relearned, rb, regraded = rows
    assert unknown["mastery"] == "unknown"
    # Luật 16/12: mọi mức trước hạn bị chặn; muốn chấm lại phải rollback.
    assert known["blocked"] is True
    assert forgotten["blocked"] is True
    assert relearned["blocked"] is True
    assert rb["rolledBack"] is True and rb["restored"] is None
    assert regraded["mastery"] == "known" and regraded["unchanged"] is False


def test_regression_wired_into_ci():
    assert "tests/test_known_repeat_before_due_fsrs_regression.py" in CI
