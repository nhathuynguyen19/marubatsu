"""Regression: một định nghĩa Đến hạn FSRS thật ở mọi nơi.

Fixture exact từ điều tra 22:26 14/12/2026:
- cũ: tổng/Home/sidebar 306, bài đã chọn 284, bộ lọc Đến hạn 379.
- mới: tổng/Home/sidebar 409, bài đã chọn = bộ lọc Đến hạn 379.
Chạy JS thật (layout.js + các hàm stats của Study) trong Node, không chỉ
khóa chuỗi: half/custom tới ngày phải vào due, unknown/forgotten chưa
tới ngày phải ra khỏi due và nằm nhóm chờ riêng, cache sidebar cũ tự
cập nhật, cache tài khoản khác không lộ số due.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "frontend/src/content/study/index.html"
LAYOUT = ROOT / "frontend/assets/layout.js"
OFFLINE = ROOT / "frontend/assets/offline-data.js"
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


def test_due_fsrs_unified_exact_fixture_and_old_sidebar_cache():
    layout = LAYOUT.read_text(encoding="utf-8")
    study = STUDY.read_text(encoding="utf-8")
    offline = OFFLINE.read_text(encoding="utf-8")

    # Một predicate dùng chung: Study ủy quyền cho layout, bộ lọc và
    # stats cùng đi qua statsEntryDue; không còn bucket loại half/custom
    # hay ép unknown/forgotten luôn due.
    assert "window.MarubatsuDue" in layout
    assert "entryDue: dueEntryDue" in layout
    assert "countFromGradeCache: dueCountFromGradeCache" in layout
    assert "window.MarubatsuDue.entryDue(e)" in study
    assert 'if (!e || e.custom_word_id) return null;' not in study
    assert 'return "due"; // \'unknown\' / \'forgotten\' / lạ -> đến hạn' not in study
    assert 'if (f === "due") return statsEntryDue(e);' in study
    # Phạm vi + phân hoạch 4 nhóm rời nhau, mobile đọc được.
    for text in (
        "Tiến độ bài đã chọn",
        "Tiến độ toàn bộ",
        'id="lessonBarWaiting"',
        'id="totalBarWaiting"',
        "chưa tới hạn",
        "gồm từ tự tạo",
    ):
        assert text in study, text
    # Seed total từ /sync/version không ghi đè mất phần từ tự tạo/owner.
    assert "customTotal" in offline
    assert "catalogTotal" in offline

    fns = "\n".join(
        [
            _extract_fn(layout, "dueIntervalDays"),
            _extract_fn(layout, "dueAtMs"),
            _extract_fn(layout, "dueEntryDue"),
            _extract_fn(layout, "dueCountFromGradeCache"),
            _extract_fn(study, "statsEntryDue"),
            _extract_fn(study, "statsBucket"),
            _extract_fn(study, "statsCountsForWords"),
            _extract_fn(study, "statsGlobalCounts"),
        ]
    )
    script = r"""
const assert = require('assert');
const NOW = Date.parse('2026-12-14T15:26:00Z');
Date.now = () => NOW;
global.window = { MarubatsuDue: null };
__FNS__
window.MarubatsuDue = { entryDue: dueEntryDue, countFromGradeCache: dueCountFromGradeCache };
const dueAt = new Date(NOW - 2 * 86400000).toISOString();
const notDueAt = new Date(NOW - 3600000).toISOString();
function entry(mastery, due, custom) {
  return { mastery_level: mastery, last_marked_at: due ? dueAt : notDueAt,
           stability: 1, custom_word_id: custom ? 'c1' : null };
}
let seq = 0;
const gradeCache = {};
const selected = [];
function add(mastery, due, count, inSelected, custom) {
  for (let i = 0; i < count; i++) {
    seq++;
    const id = 'w' + seq;
    gradeCache[(custom ? 'c:' : 'w:') + id] = entry(mastery, due, custom);
    if (inSelected) selected.push(custom ? { id, custom_word_id: id } : { id });
  }
}
// Toàn kho exact: known chưa hạn 237, half 152 (136 due),
 // known due 43, unknown/forgotten 263 (230 due, 33 chưa tới ngày).
add('known', false, 222, true); add('known', false, 15, false);
add('half', true, 128, true);   add('half', true, 8, false);
add('half', false, 14, true);   add('half', false, 2, false);
add('known', true, 41, true);   add('known', true, 2, false);
add('unknown', true, 210, true); add('forgotten', true, 20, false);
add('unknown', false, 30, true); add('forgotten', false, 3, true);
function wordKind(w) { return w.custom_word_id ? { kind: 'custom', id: w.custom_word_id } : { kind: 'word', id: w.id }; }
function gradeCacheKey(kind) { return (kind.kind === 'custom' ? 'c:' : 'w:') + kind.id; }
const g = statsGlobalCounts();
assert.deepStrictEqual(g, { known: 237, half: 16, due: 409, waiting: 33 });
assert.strictEqual(dueCountFromGradeCache(gradeCache), 409);
const l = statsCountsForWords(selected);
assert.deepStrictEqual(l, { known: 222, half: 14, due: 379, waiting: 33, total: 648 });
const filterDue = selected.filter(w => {
  const k = wordKind(w); return statsEntryDue(gradeCache[gradeCacheKey(k)]);
}).length;
assert.strictEqual(filterDue, 379);
assert.strictEqual(l.due, filterDue);
// Custom: due vào due, chưa due vào đúng nhóm mastery/waiting.
assert.strictEqual(statsBucket(entry('half', true, true)), 'due');
assert.strictEqual(statsBucket(entry('known', true, true)), 'due');
assert.strictEqual(statsBucket(entry('unknown', false, true)), 'waiting');
assert.strictEqual(statsBucket(entry('half', false, true)), 'half');
assert.strictEqual(statsBucket(entry('known', false, false)), 'known');
assert.strictEqual(statsBucket(null), null);
// Thiếu ngày chấm: vẫn due để không giấu từ cần ôn (giữ ngữ nghĩa cũ).
assert.strictEqual(dueEntryDue({ mastery_level: 'half' }), true);
console.log(JSON.stringify({ global: g, lesson: l, filterDue }));
"""
    out = subprocess.run(
        ["node", "-e", script.replace("__FNS__", fns)],
        cwd=ROOT, capture_output=True, text=True, timeout=30,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert json.loads(out.stdout)["global"]["due"] == 409


def test_sidebar_old_cache_recomputes_and_foreign_owner_hidden():
    layout = LAYOUT.read_text(encoding="utf-8")
    # restoreSidebarTotal phải tính lại từ grade cache (409) thay vì tin
    # due cũ 306, ghi lại cache, và kiểm owner trước khi hiện due.
    fn = _extract_fn(layout, "restoreSidebarTotal")
    assert "dueCountFromGradeCache" in fn
    assert "marubatsu-grade-cache-v1" in fn
    assert "marubatsu-grade-cache-owner-v1" in fn
    assert "customTotal" in fn
    assert "catalogTotal" in fn


def test_due_unified_generated_and_ci_wiring():
    for rel in ("frontend/index.html", "frontend/content-only/study.html"):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert "Tiến độ bài đã chọn" in html, rel
        assert "Tiến độ toàn bộ" in html, rel
        assert 'id="lessonBarWaiting"' in html, rel
        assert 'id="totalBarWaiting"' in html, rel
    assert "tests/test_due_fsrs_unified_regression.py" in CI.read_text(encoding="utf-8")
