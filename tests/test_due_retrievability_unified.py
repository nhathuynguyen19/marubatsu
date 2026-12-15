"""BUG 13:48 15/12/2026 ('yobimasu'): biểu đồ dưới 90%, nhãn
đến hạn ngày mai, nhưng bộ lọc Học đã hiện Đến hạn.

Một nguồn sự thật: due = last_marked_at + clamp(round(stability),
1, 36500) ngày (interval FSRS đã duyệt). R thật tại due có thể
trên/dưới 90% khi round(stability) lệch stability; biểu đồ không
được ép chấm due lên 90% hay lấy độ dài interval làm nhãn còn
bao lâu nữa tới hạn.
"""

from __future__ import annotations

import json
import math
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.services.common import fsrs_due_at, fsrs_retrievability

ROOT = Path(__file__).resolve().parents[1]
DAY = 86400000


def _run_js(script: str):
    out = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True,
        text=True, timeout=30,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    return json.loads(out.stdout)


def test_server_due_and_retrievability_one_source():
    last = datetime(2026, 12, 14, 6, 48, tzinfo=timezone.utc)
    # Again đầu: S=0.40255, interval kẹp 1 ngày; R qua 90% trước due.
    due = fsrs_due_at(last, 0.40255)
    assert due == last + timedelta(days=1)
    assert fsrs_retrievability(0.40255, 0.45) < 0.9
    assert math.isclose(
        fsrs_retrievability(0.40255, 1),
        (1 + (19 / 81) / 0.40255) ** -0.5,
    )
    # Làm tròn lên: S=2.6 -> due 3 ngày, R<90% ở ngày 2,8.
    assert fsrs_due_at(last, 2.6) == last + timedelta(days=3)
    assert fsrs_retrievability(2.6, 2.8) < 0.9
    # Làm tròn xuống: S=1.4 -> due 1 ngày, R tại due vẫn trên 90%.
    assert fsrs_due_at(last, 1.4) == last + timedelta(days=1)
    assert fsrs_retrievability(1.4, 1) > 0.9
    # Biên .5 khớp Math.round phía client, không bankers rounding.
    assert fsrs_due_at(last, 2.5) == last + timedelta(days=3)
    assert fsrs_due_at(last, 4.5) == last + timedelta(days=5)


def test_client_due_filter_chart_exact_sequence():
    layout = (ROOT / "frontend/assets/layout.js").read_text()
    grade = (ROOT / "frontend/assets/fsrs-grade.js").read_text()
    script = r"""
global.window = global;
__LAYOUT_DUE__
__GRADE__
const DAY = 86400000;
const now = Date.parse('2026-12-15T06:48:00Z'); // 13:48 Asia/Saigon
function entry(stability, elapsedDays, mastery='half') {
  return {mastery_level: mastery, stability, difficulty: 5, reps: 1,
    last_marked_at: new Date(now - elapsedDays * DAY).toISOString()};
}
const cases = {
  // yobimasu-like: interval 1 ngày đã qua 1,2 ngày, R<90, filter due;
  // nhãn biểu đồ không được nói ngày mai chỉ vì intervalDays=1.
  duePast: entry(1.18385, 1.2),
  // S nhỏ: R<90 trước due ngày mai, filter chưa due.
  smallBeforeDue: entry(0.40255, 0.45, 'unknown'),
  // Làm tròn lên: R<90 trước due, filter chưa due.
  roundUpBeforeDue: entry(2.6, 2.8, 'known'),
  // Làm tròn xuống: due đã tới dù R tại due >90.
  roundDownDue: entry(1.4, 1.0, 'known'),
  // Biên đúng due / trước due 1ms.
  exactDue: entry(3.173, 3, 'known'),
  justBeforeDue: entry(3.173, 3 - 1 / DAY, 'known'),
};
const out = {};
for (const [name, e] of Object.entries(cases)) {
  const segments = MarubatsuGrade.curveSegments(e, [], now);
  const seg = segments.find(s => s.kind === 'current');
  const projected = segments.find(s => s.kind === 'projected');
  out[name] = {
    due: MarubatsuDue.entryDue(e, now),
    gradeDue: MarubatsuGrade.entryDue(e, now),
    dueAt: MarubatsuGrade.fsrsDueAt(e),
    segmentEnd: seg.end,
    renderEnd: seg.renderEnd,
    projectedStart: projected && projected.start,
    intervalDays: seg.intervalDays,
    rNow: MarubatsuGrade.fsrsRetrievability(
      e.stability, (now - Date.parse(e.last_marked_at)) / DAY),
    rDue: seg.retrievabilityAtDue,
  };
}
console.log(JSON.stringify(out));
"""
    import re
    due_js = re.search(
        r"function dueIntervalDays.*?window\.MarubatsuDue = \{.*?\};",
        layout, re.S,
    ).group(0)
    out = _run_js(script.replace("__LAYOUT_DUE__", due_js)
                  .replace("__GRADE__", grade))
    assert out["duePast"]["due"] is True
    assert out["duePast"]["rNow"] < 0.9
    assert out["smallBeforeDue"]["due"] is False
    assert out["smallBeforeDue"]["rNow"] < 0.9
    assert out["roundUpBeforeDue"]["due"] is False
    assert out["roundUpBeforeDue"]["rNow"] < 0.9
    assert out["roundDownDue"]["due"] is True
    assert out["roundDownDue"]["rDue"] > 0.9
    assert out["exactDue"]["due"] is True
    assert out["justBeforeDue"]["due"] is False
    # Quá hạn: đường hiện tại kéo tới now, dự kiến chỉ bắt đầu từ
    # lúc ôn thật giả định (now), không reset R trong quá khứ.
    assert out["duePast"]["renderEnd"] > out["duePast"]["segmentEnd"]
    assert out["duePast"]["projectedStart"] > out["duePast"]["segmentEnd"]
    assert out["smallBeforeDue"]["projectedStart"] == \
        out["smallBeforeDue"]["segmentEnd"]
    for case in out.values():
        assert case["gradeDue"] == case["due"]
        assert case["segmentEnd"] == case["dueAt"]


def test_chart_and_card_labels_use_remaining_not_interval_length():
    lookup = (ROOT / "frontend/src/content/lookup/index.html").read_text()
    study = (ROOT / "frontend/src/content/study/index.html").read_text()
    home = (ROOT / "frontend/src/content/home/index.html").read_text()
    # Chấm due ở R thật, nhãn còn lại theo dueAt; không ép Y(0.9),
    # không intervalDays===1 -> ngày mai.
    assert "cur.retrievabilityAtDue" in lookup
    assert "miniDueRelativeLabel(cur.end" in lookup
    assert "cur.intervalDays === 1 ? 'ngày mai'" not in lookup
    assert "ngưỡng nhớ 90% → đến hạn" not in lookup
    assert "seg.renderEnd" in lookup
    assert "var yMin" in lookup
    assert "miniCurveLabelLayout(X(nowMs)" in lookup  # nhãn Hôm nay neo đúng nét dọc, không kẹp tâm
    # Thẻ Học: S<0,5 vẫn interval kẹp 1 ngày như predicate chung.
    assert "Math.round(entry.stability) * 86400000" not in study
    assert "MarubatsuGrade.fsrsDueAt(entry)" in study
    # Catalog về đủ không hồi sinh session ngoài bộ lọc nghiêm.
    reconcile = study[study.index("function reconcileQueueAfterCatalog"):]
    assert "sessionOutsideFilter2" in reconcile
    assert "wordMatchesDeckFilter(w)" in reconcile
    # Home dùng cùng predicate, không ép unknown/forgotten luôn due
    # hay loại half/custom khỏi Đến hạn. layout.js nạp defer nên
    # Home phải chờ DOMContentLoaded mới gọi MarubatsuDue.
    assert "window.MarubatsuDue.entryDue(e)" in home
    assert "if (e.mastery_level === \"half\") return;" not in home
    assert "unknown / forgotten / la -> den han" not in home
    assert "function initHomeHero()" in home
    assert "document.addEventListener(\"DOMContentLoaded\", initHomeHero" in home


def test_generated_and_ci_wiring():
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "tests/test_due_retrievability_unified.py" in ci
    for rel in ("frontend/content-only/lookup.html",
                "frontend/content-only/study.html",
                "frontend/content-only/home.html"):
        html = (ROOT / rel).read_text()
        assert "cur.intervalDays === 1 ? 'ngày mai'" not in html, rel
