"""Regression bug sugu 14:03 15/12/2026.

Từ vừa chấm Chưa thuộc (FSRS interval tối thiểu 1 ngày) không còn
Đến hạn, nhưng session học lại vẫn giữ/xếp lại từ trong deck bộ lọc
nghiêm Đến hạn. Học lại trong buổi chỉ được giữ ngoài predicate ở
Tuần tự/Ngẫu nhiên; bộ lọc nghiêm (Đến hạn/Chưa thuộc/Chưa học) chỉ
giữ từ còn khớp predicate. Deck cũ cũng phải tỉa khi tiến độ đổi ở
modal Tra cứu/tab khác rồi quay lại Học.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "frontend/src/content/study/index.html"
LAYOUT = ROOT / "frontend/assets/layout.js"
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


def test_sugu_unknown_leaves_due_filter_exact_sequence():
    study = STUDY.read_text(encoding="utf-8")
    layout = LAYOUT.read_text(encoding="utf-8")

    # Một cổng session dùng chung cho chấm/restore/reconcile/prune:
    # ngoài predicate chỉ Tuần tự/Ngẫu nhiên, không phải Đến hạn.
    assert "function sessionOutsideFilterAllowed(" in study
    assert "function shouldSessionRequeue(" in study
    schedule = study.split("function scheduleRequeueAdvance(")[1].split(
        "function placeDeckFilterDropdown"
    )[0]
    assert "shouldSessionRequeue(gradedWord, count)" in schedule
    assert "leavesQueue" in schedule
    assert "Đã rời hàng đợi" in schedule
    advance = study.split("function advanceFromRequeue(")[1].split(
        "function advanceFromKnownGrade"
    )[0]
    assert "pending.leavesQueue" in advance
    assert "removePendingExcludedCurrent()" in advance
    # Quay lại Học / tab khác đổi grade cache: nạp lại + tỉa deck cũ.
    assert "function refreshExternalGradeCache(" in study
    assert "refreshExternalGradeCache();" in study.split(
        "function onViewShown("
    )[1].split("function shouldLoadImmediately")[0]
    assert 'addEventListener("storage"' in study

    fns = "\n".join(
        [
            _extract_fn(layout, "dueIntervalDays"),
            _extract_fn(layout, "dueAtMs"),
            _extract_fn(layout, "dueEntryDue"),
            _extract_fn(study, "statsEntryDue"),
            _extract_fn(study, "wordKind"),
            _extract_fn(study, "gradeCacheKey"),
            _extract_fn(study, "gradeEntryFor"),
            _extract_fn(study, "entryEverKnown"),
            _extract_fn(study, "wordMatchesDeckFilter"),
            _extract_fn(study, "sessionOutsideFilterAllowed"),
            _extract_fn(study, "shouldSessionRequeue"),
            _extract_fn(study, "pruneDeckAfterSync"),
        ]
    )
    script = r"""
const assert = require('assert');
const NOW = Date.parse('2026-12-15T07:03:00Z'); // 14:03 Asia/Saigon
Date.now = () => NOW;
global.window = { MarubatsuDue: null };
const SESSION_REQUEUE_MAX = 3;
__FNS__
window.MarubatsuDue = { entryDue: dueEntryDue };
const OLD = new Date(NOW - 3 * 86400000).toISOString();
const TODAY = new Date(NOW).toISOString();
let deckFilter = 'due', deckMode = 'sequential';
let words = [{id:'sugu'}, {id:'due-word'}];
let curIdx = 1, queueDetermined = true, queuePartial = false;
let pendingExcludedWordId = null, sessionPendingRequeue = null;
let sessionRequeueCounts = {sugu: 1};
let sessionReviewRounds = {sugu: 2};
function curWord() { return words[curIdx] || null; }
function renderWord() {}
function refreshCountSnapshots() {}
let gradeCache = {
  // sugu vừa chấm Chưa thuộc hôm nay: interval 1 ngày, chưa due.
  'w:sugu': {mastery_level:'unknown', last_marked_at:TODAY,
    stability:0.4, difficulty:7, reps:0, ever_known:false},
  'w:due-word': {mastery_level:'known', last_marked_at:OLD,
    stability:1, difficulty:5, reps:2, ever_known:true},
};
assert.strictEqual(wordMatchesDeckFilter(words[0], 'due'), false);
assert.strictEqual(shouldSessionRequeue(words[0], 0), false);
assert.strictEqual(shouldSessionRequeue(words[0], 3), false);
// Cùng từ ở Chưa thuộc vẫn học lại; Tuần tự/Ngẫu nhiên giữ session
// cả khi predicate FSRS không còn khớp (vd Quên).
assert.strictEqual(shouldSessionRequeue(words[0], 0, 'unknown'), true);
assert.strictEqual(shouldSessionRequeue(words[0], 0, 'default'), true);
assert.strictEqual(shouldSessionRequeue(words[0], 0, 'all'), true);
assert.strictEqual(shouldSessionRequeue(words[0], 0, 'unlearned'), false);
// Deck Đến hạn cũ + session count không được giữ sugu sau sync/cache.
const removed = pruneDeckAfterSync();
assert.strictEqual(removed, 1);
assert.deepStrictEqual(words.map(w => w.id), ['due-word']);
assert.strictEqual(curIdx, 0);
// Tuần tự vẫn giữ session học lại như luật buổi hiện hành.
deckFilter = 'default';
words = [{id:'sugu'}, {id:'due-word'}]; curIdx = 1;
assert.strictEqual(pruneDeckAfterSync(), 0);
assert.deepStrictEqual(words.map(w => w.id), ['sugu', 'due-word']);
console.log(JSON.stringify({removed, deck: words.map(w => w.id)}));
"""
    out = subprocess.run(
        ["node", "-e", script.replace("__FNS__", fns)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        env={"PATH": "/usr/bin:/bin:/usr/local/bin", "TZ": "Asia/Saigon"},
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert json.loads(out.stdout)["removed"] == 1


def test_sugu_generated_and_ci_wiring():
    for rel in ("frontend/index.html", "frontend/content-only/study.html"):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert "shouldSessionRequeue" in html, rel
        assert "refreshExternalGradeCache" in html, rel
    assert "tests/test_sugu_unknown_due_filter_regression.py" in CI.read_text(
        encoding="utf-8"
    )
