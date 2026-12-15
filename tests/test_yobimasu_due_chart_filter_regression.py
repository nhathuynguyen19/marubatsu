"""Regression bug yobimasu 13:48 15/12/2026.

Một nguồn sự thật lịch ôn: due = last_marked_at + round(stability) ngày
(kẹp [1, 36500]). Đường cong dùng stability thật nên R hôm nay có thể
dưới 90% trước due (stability 2,52 -> interval 3) hoặc trên 90% sau due
(stability 3,4 -> interval 3); nhãn due phải theo thời gian còn lại/
quá hạn thật, không theo interval gốc. Bộ lọc Đến hạn chỉ nhận entry
đã tới due; session khôi phục sau catalog nền không được chèn từ chưa
due vào bộ lọc nghiêm.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOOKUP = ROOT / "frontend/src/content/lookup/index.html"
STUDY = ROOT / "frontend/src/content/study/index.html"
LAYOUT = ROOT / "frontend/assets/layout.js"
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


def test_yobimasu_due_chart_filter_exact_sequence():
    lookup = LOOKUP.read_text(encoding="utf-8")
    study = STUDY.read_text(encoding="utf-8")
    layout = LAYOUT.read_text(encoding="utf-8")
    grade = GRADE.read_text(encoding="utf-8")

    # Nhãn chart không được suy từ interval gốc: interval 1 nhưng đã
    # quá hạn vẫn phải ghi đã đến hạn, không ghi "ngày mai".
    assert "cur.intervalDays === 1 ? 'ngày mai'" not in lookup
    assert "miniDueRelativeLabel(cur.end" in lookup
    assert "Y(cur.retrievabilityAtDue)" in lookup
    assert "ngưỡng nhớ 90% → đến hạn" not in lookup
    # Catalog nền về đủ: session khôi phục phải qua cùng cổng bộ lọc
    # nghiêm như applyQueue, không chèn từ chưa due vào Đến hạn.
    reconcile = study.split("function reconcileQueueAfterCatalog()")[1].split(
        "function setDeckFilter"
    )[0]
    assert "sessionOutsideFilter2" in reconcile
    assert "wordMatchesDeckFilter(w)" in reconcile

    fns = "\n".join(
        [
            _extract_fn(layout, "dueIntervalDays"),
                _extract_fn(layout, "dueAtMs"),
            _extract_fn(layout, "dueEntryDue"),
            _extract_fn(lookup, "miniFmtDate"),
            _extract_fn(lookup, "miniDueRelativeLabel"),
            _extract_fn(lookup, "miniDueText"),
        ]
    )
    script = r"""
const assert = require('assert');
const NOW = Date.parse('2026-12-15T06:48:00Z'); // 13:48 Asia/Saigon
Date.now = () => NOW;
global.window = {};
__FNS__
window.MarubatsuDue = { entryDue: dueEntryDue };
require(__GRADE_PATH__);
const G = window.MarubatsuGrade;
function entry(stability, elapsedDays, mastery) {
  return { mastery_level: mastery || 'half', stability,
    difficulty: 5, reps: 1, ever_known: true,
    last_marked_at: new Date(NOW - elapsedDays * 86400000).toISOString() };
}
function probe(e) {
  const seg = G.curveSegments(e, [], NOW).find(s => s.kind === 'current');
  return { due: dueEntryDue(e), dueAt: G.fsrsDueAt(e), segEnd: seg.end,
    rNow: G.fsrsRetrievability(e.stability, (NOW - Date.parse(e.last_marked_at)) / 86400000), rDue: seg.retrievabilityAtDue,
    label: miniDueText(e), chartLabel: miniDueRelativeLabel(seg.end, NOW) };
}
// Ca Chủ tịch: S=2,52, đã qua 2,55 ngày, interval 3 -> due sau
// nửa đêm 16/12 giờ VN, R hôm nay dưới 90%, bộ lọc Đến hạn phải loại.
let a = probe(entry(2.52, 2.55));
assert.strictEqual(a.due, false);
assert.ok(a.rNow < 0.9 && a.rNow > 0.898, a);
assert.strictEqual(a.dueAt, a.segEnd);
assert.ok(a.rDue < 0.9, a);
assert.strictEqual(a.label, 'Ngày mai');
assert.strictEqual(a.chartLabel, 'ngày mai');
// Interval 1 nhưng chấm cách đây 1,2 ngày: đã quá hạn, R dưới 90%,
// nhãn cũ ghi "ngày mai" là sai; bộ lọc Đến hạn phải nhận.
let b = probe(entry(1.18, 1.2));
assert.strictEqual(b.due, true);
assert.ok(b.rNow < 0.9, b);
assert.strictEqual(b.label, 'Đã đến hạn');
assert.strictEqual(b.chartLabel, 'đã đến hạn');
// Stability nhỏ: S=0,4, qua 0,45 ngày, interval 1, due ngày mai,
// R đã dưới 90% nhưng chưa due.
let c = probe(entry(0.4, 0.45, 'unknown'));
assert.strictEqual(c.due, false);
assert.ok(c.rNow < 0.9, c);
assert.strictEqual(c.label, 'Ngày mai');
// Làm tròn xuống: S=3,4, qua 3,2 ngày, interval 3, đã due dù R>90%.
let d = probe(entry(3.4, 3.2, 'known'));
assert.strictEqual(d.due, true);
assert.ok(d.rNow > 0.9 && d.rDue > 0.9, d);
assert.strictEqual(d.label, 'Đã đến hạn');
console.log(JSON.stringify({a, b, c, d}));
"""
    script = script.replace("__FNS__", fns).replace(
        "__GRADE_PATH__", json.dumps(str(GRADE))
    )
    out = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, text=True,
        timeout=30, env={"PATH": "/usr/bin:/bin:/usr/local/bin", "TZ": "Asia/Saigon"},
    )
    assert out.returncode == 0, out.stdout + out.stderr
    data = json.loads(out.stdout)
    assert data["a"]["due"] is False and data["b"]["due"] is True
    # Server round nửa lên khớp JS Math.round tại biên x,5.
    from app.services.common import fsrs_interval_days
    assert fsrs_interval_days(2.5) == 3
    assert fsrs_interval_days(0.4) == 1


def test_yobimasu_generated_and_ci_wiring():
    for rel in ("frontend/tra-cuu.html", "frontend/content-only/lookup.html"):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert "miniDueRelativeLabel" in html, rel
        assert "Đã đến hạn" in html, rel
        assert "cur.intervalDays === 1 ? 'ngày mai'" not in html, rel
    assert "tests/test_yobimasu_due_chart_filter_regression.py" in CI.read_text(
        encoding="utf-8"
    )
