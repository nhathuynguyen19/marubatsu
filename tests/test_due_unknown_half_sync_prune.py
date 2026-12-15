"""Regression: Đến hạn hiện lại sau chấm Unknown/Half + sync hai máy.

Chủ tịch báo 11:03 15/12/2026: điện thoại chấm Chưa thuộc/Thuộc 50-50
cho từ Đến hạn, đồng bộ lên; laptop bấm đồng bộ lại vẫn thấy các từ
đó ở bộ lọc Đến hạn.

Nguyên nhân: (1) sync xong reloadCachesFromLocal chỉ nạp cache/counts,
không loại khỏi deck đang mở các từ FSRS đã ra khỏi bộ lọc; (2) restore
snapshot deck_order + session_requeue_counts chèn lại từ session của
máy kia vào bộ lọc nghiêm (due/unknown/unlearned) dù không còn khớp.
Cập nhật sugu 14:03: session học lại ngoài predicate chỉ giữ ở Tuần tự/Ngẫu nhiên; deck Đến hạn nghiêm tỉa cả session đã ra khỏi due.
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


def test_laptop_due_deck_prunes_phone_graded_unknown_half_after_sync():
    study = STUDY.read_text(encoding="utf-8")
    layout = LAYOUT.read_text(encoding="utf-8")
    # Sync xong phải tỉa deck, không chỉ nạp cache/counts.
    assert "pruneDeckAfterSync()" in study
    # Restore snapshot: bộ lọc nghiêm chỉ chèn lại từ còn khớp bộ lọc;
    # session deck chỉ giữ ngoài bộ lọc ở Tuần tự/Ngẫu nhiên.
    assert 'sessionOutsideFilterAllowed()' in study
    assert "wordMatchesDeckFilter(w)" in study.split(
        "Snapshot buoi: chi tu Chua/Quen/50-50"
    )[1].split("reorderDeckByIds(target.deck_order)")[0]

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
            _extract_fn(study, "pruneDeckAfterSync"),
        ]
    )
    script = r"""
const assert = require('assert');
const NOW = Date.parse('2026-12-15T04:03:00Z');
Date.now = () => NOW;
global.window = { MarubatsuDue: null };
__FNS__
window.MarubatsuDue = { entryDue: dueEntryDue };
const OLD = new Date(NOW - 3 * 86400000).toISOString();
const TODAY = new Date(NOW).toISOString();
// Laptop đang mở bộ lọc Đến hạn: 4 từ đều due trước sync.
let deckFilter = 'due', deckMode = 'sequential';
let words = [{id:'w-unknown'},{id:'w-half'},{id:'w-due'},{id:'w-session'}];
let curIdx = 0, queueDetermined = true, queuePartial = false;
let pendingExcludedWordId = null, sessionPendingRequeue = null;
// w-session là session học lại nhưng deck Đến hạn nghiêm không giữ ngoài due.
let sessionRequeueCounts = {'w-session': 1};
let sessionReviewRounds = {};
function curWord() { return words[curIdx] || null; }
function renderWord() {}
function refreshCountSnapshots() {}
let gradeCache = {
  'w:w-unknown': {mastery_level:'known', last_marked_at:OLD, stability:1, ever_known:true},
  'w:w-half': {mastery_level:'known', last_marked_at:OLD, stability:1, ever_known:true},
  'w:w-due': {mastery_level:'known', last_marked_at:OLD, stability:1, ever_known:true},
  'w:w-session': {mastery_level:'unknown', last_marked_at:TODAY, stability:0.4, ever_known:false},
};
assert.strictEqual(words.filter(w => wordMatchesDeckFilter(w)).length, 3);
// Điện thoại chấm Unknown + Half hôm nay, sync push; laptop sync pull
// gộp progress mới (last_marked hôm nay, interval tối thiểu 1 ngày).
gradeCache['w:w-unknown'] = {mastery_level:'unknown', last_marked_at:TODAY, stability:0.4, ever_known:true};
gradeCache['w:w-half'] = {mastery_level:'half', last_marked_at:TODAY, stability:2, ever_known:true};
const removed = pruneDeckAfterSync();
assert.strictEqual(removed, 3);
assert.deepStrictEqual(words.map(w => w.id), ['w-due']);
assert.strictEqual(curIdx, 0);
// Counts due thật = 1; session chỉ ở lại deck Tuần tự/Ngẫu nhiên.
assert.strictEqual(words.filter(w => statsEntryDue(gradeEntryFor(w))).length, 1);
console.log(JSON.stringify({deck: words.map(w => w.id), removed}));
"""
    out = subprocess.run(
        ["node", "-e", script.replace("__FNS__", fns)],
        cwd=ROOT, capture_output=True, text=True, timeout=30,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert json.loads(out.stdout)["removed"] == 3


def test_due_sync_prune_generated_and_ci_wiring():
    for rel in ("frontend/index.html", "frontend/content-only/study.html"):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert "pruneDeckAfterSync" in html, rel
    assert "tests/test_due_unknown_half_sync_prune.py" in CI.read_text(
        encoding="utf-8"
    )


def test_sync_interrupted_by_deploy_reload_resumes_and_defers_sw_reload():
    """Exact-sequence 11:06 15/12: bam Dong bo -> deploy doi version ->
    ensureFresh reload trang truoc khi /sync/push gui -> sync mat lang le,
    bo loc Den han con du lieu cu. Khoa: marker resume ghi TRUOC request,
    check() sau reload tu dong bo tiep + toast aria-live, SW controllerchange
    hoan reload khi sync dang chay."""
    sync = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")
    auth = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")
    swreg = (ROOT / "frontend/assets/sw-register.js").read_text(encoding="utf-8")
    # Marker ghi truoc request slim, xoa khi xong/loi da thong bao.
    assert "marubatsu-sync-resume-v1:" in sync
    mark_at = sync.index("markSyncResume(uid)")
    push_at = sync.index('authedApi("/sync/push?slim=1"')
    assert mark_at < push_at
    assert "clearSyncResume(uid)" in sync
    # Sau reload: check() thay marker thi tu dong bo tiep + thong bao ro.
    assert "getSyncResume(uid)" in sync
    assert "Đang đồng bộ tiếp" in sync
    assert 'reason: "resumed-sync"' in sync
    # ensureFresh reload do deploy: marker da ghi o pushNow truoc khi goi
    # authedApi nen reload khong lam mat y dinh dong bo.
    assert "syncVersionCheck" in auth and "location.reload()" in auth
    # SW moi khong reload cat ngang sync dang chay.
    assert "isSyncing" in swreg
    assert "sẽ tải lại sau khi đồng bộ xong" in swreg
