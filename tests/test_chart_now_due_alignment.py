"""BUG 14:02 15/12/2026 (chottoonegaigaarundesuga).

Thẻ Học hiện Chưa thuộc · Đến hạn nhưng trong sơ đồ chấm Đến hạn và
nhãn Hôm nay không căn thẳng với nét kẻ dọc now. Nguyên nhân cần khóa:
render gọi Date.now() nhiều lần, nhãn Hôm nay bị kẹp tâm vào
[L+18, W-R-18] nên rời nét dọc ở hai biên, nhãn Đến hạn/Hôm nay cùng
hàng khi due sát now nên chồng nhau, nhãn dự kiến chen ở biên phải.

Một nguồn thời gian nowMs cho curveSegments/nét dọc/nhãn; nhãn neo
start/middle/end tại đúng x của mốc; due sát now thì tách hàng.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOOKUP = ROOT / "frontend/src/content/lookup/index.html"
GRADE = ROOT / "frontend/assets/fsrs-grade.js"
CI = ROOT / ".github/workflows/ci.yml"


def _extract_fn(source: str, name: str) -> str:
    start = source.index(f"function {name}(")
    brace = source.index("{", start)
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start : i + 1]
    raise AssertionError(f"không trích được {name}")


def test_chart_now_due_alignment_exact_sequence():
    lookup = LOOKUP.read_text(encoding="utf-8")
    render = lookup.split("function renderMiniCurve(entry){")[1].split(
        "function renderMiniForm(){"
    )[0]
    # Một mốc now duy nhất cho segments + nét dọc + nhãn tương đối.
    assert "var nowMs = Date.now();" in render
    assert "curveSegments(entry, history, nowMs)" in render
    assert render.count("Date.now()") == 1
    assert "miniDueRelativeLabel(cur.end, nowMs)" in render
    # Không kẹp tâm nhãn Hôm nay rời khỏi nét dọc nữa.
    assert "Math.max(L + 18, Math.min(W - Rr - 18, X(now)))" not in render
    assert "miniCurveLabelLayout(X(nowMs), cur ? X(cur.end) : null, W, L, Rr)" in render
    # Chấm due có nét tick dọc xuống trục tại đúng X(cur.end).
    assert 'data-chart-marker="due-tick"' in render
    assert 'data-chart-marker="now-line"' in render
    assert 'data-chart-marker="now-label"' in render
    assert 'data-chart-marker="due-label"' in render

    layout_fn = _extract_fn(lookup, "miniCurveLabelLayout")
    script = r"""
const assert = require('assert');
__LAYOUT_FN__
global.window = {};
require(__GRADE_PATH__);
const G = window.MarubatsuGrade;
const DAY = 86400000;
const NOW = Date.parse('2026-12-15T07:02:00Z'); // 14:02 Asia/Saigon
const W = 340, L = 34, Rr = 8;
function entry(stability, elapsedDays, mastery) {
  return { mastery_level: mastery || 'unknown', stability, difficulty: 6,
    reps: 0, ever_known: false,
    last_marked_at: new Date(NOW - elapsedDays * DAY).toISOString() };
}
function history() {
  const rows = [];
  for (let i = 0; i < 8; i++) rows.push({
    graded_at: new Date(NOW - (60 - i * 7) * DAY).toISOString(),
    stability_after: 3 + i * 4, difficulty_after: 5,
    reps_after: i + 1, grade: 'good', mastery_after: 'known' });
  return rows;
}
function geometry(e, hist) {
  const segs = G.curveSegments(e, hist || [], NOW);
  const cur = segs.find(s => s.kind === 'current');
  const t0 = segs[0].start;
  const totalDays = Math.max(1, (segs[segs.length - 1].end - t0) / DAY);
  const X = ms => L + (W - L - Rr) *
    Math.sqrt(Math.max(0, (ms - t0) / DAY) / totalDays);
  const xNow = X(NOW), xDue = X(cur.end);
  return { segs, cur, xNow, xDue,
    layout: miniCurveLabelLayout(xNow, xDue, W, L, Rr) };
}
// Ca Chủ tịch: chưa thuộc, đã đến hạn (due trước now 0,2 ngày),
// có lịch sử dài -> xDue sát xNow, nhãn phải tách hàng, chấm due
// không được nằm phải nét now.
let a = geometry(entry(0.40255, 1.2), history());
assert.ok(a.cur.end < NOW);
assert.ok(a.xDue <= a.xNow, a);
assert.strictEqual(a.layout.close, true);
assert.notStrictEqual(a.layout.nowRow, a.layout.dueRow);
assert.strictEqual(a.layout.nowX, a.xNow);
assert.strictEqual(a.layout.dueX, a.xDue);
// Đúng due: chấm due trùng nét now, vẫn tách hàng nhãn.
let b = geometry(entry(1.18, 1), history());
assert.strictEqual(b.cur.end, NOW);
assert.strictEqual(b.xDue, b.xNow);
assert.strictEqual(b.layout.close, true);
assert.notStrictEqual(b.layout.nowRow, b.layout.dueRow);
// Chưa tới due: chấm due phải nằm phải nét now.
let c = geometry(entry(2.52, 2.55, 'half'));
assert.ok(c.cur.end > NOW && c.xDue > c.xNow, c);
// Due xa theo thời gian nhưng trục sqrt nén còn <46px: chấm due
// vẫn phải nét now và nhãn vẫn tách hàng theo px thật.
let d = geometry(entry(60, 2, 'known'), history());
assert.ok(d.cur.end > NOW + 50 * DAY && d.xDue > d.xNow, d);
assert.strictEqual(d.layout.close, true);
assert.notStrictEqual(d.layout.nowRow, d.layout.dueRow);
// Biên trái (vừa chấm): nhãn Hôm nay neo start tại đúng xNow,
// không bị đẩy tâm sang phải.
let left = miniCurveLabelLayout(36, 90, W, L, Rr);
assert.strictEqual(left.nowX, 36);
assert.strictEqual(left.nowAnchor, 'start');
// Biên phải (lịch sử dài/quá hạn): nhãn neo end tại đúng xNow,
// nhãn dự kiến không chen cùng vùng.
let right = miniCurveLabelLayout(326, 325, W, L, Rr);
assert.strictEqual(right.nowX, 326);
assert.strictEqual(right.nowAnchor, 'end');
assert.strictEqual(right.dueAnchor, 'end');
assert.strictEqual(right.close, true);
assert.strictEqual(right.showProjected, false);
// Giữa biểu đồ: neo middle tại đúng x.
let mid = miniCurveLabelLayout(170, 240, W, L, Rr);
assert.strictEqual(mid.nowAnchor, 'middle');
assert.strictEqual(mid.dueAnchor, 'middle');
assert.strictEqual(mid.showProjected, true);
console.log(JSON.stringify({
  a: {xNow: a.xNow, xDue: a.xDue, layout: a.layout},
  b: {xNow: b.xNow, xDue: b.xDue},
  c: {xNow: c.xNow, xDue: c.xDue},
  d: {xNow: d.xNow, xDue: d.xDue},
}));
"""
    script = script.replace("__LAYOUT_FN__", layout_fn).replace(
        "__GRADE_PATH__", json.dumps(str(GRADE))
    )
    out = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, text=True,
        timeout=30, env={"PATH": "/usr/bin:/bin:/usr/local/bin",
                         "TZ": "Asia/Saigon"},
    )
    assert out.returncode == 0, out.stdout + out.stderr
    data = json.loads(out.stdout)
    assert data["a"]["xDue"] <= data["a"]["xNow"]
    assert data["c"]["xDue"] > data["c"]["xNow"]


def test_chart_now_due_generated_and_ci_wiring():
    for rel in ("frontend/tra-cuu.html", "frontend/content-only/lookup.html"):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert "miniCurveLabelLayout" in html, rel
        assert "Math.max(L + 18, Math.min(W - Rr - 18, X(now)))" not in html, rel
    assert "tests/test_chart_now_due_alignment.py" in CI.read_text(
        encoding="utf-8"
    )
