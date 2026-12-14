"""Regression: dòng số liệu tiến độ chỉ mỗi số + màu, aria đầy đủ.

Chủ tịch chốt thứ tự 23:05 rồi bổ sung 23:18 14/12/2026: phía dưới đã
có chú thích màu nên hai dòng Tiến độ bài đã chọn/toàn bộ chỉ hiện các
số theo đúng thứ tự/màu thanh+chú thích (đỏ Đến hạn, xám Chưa
thuộc/Quên chưa tới hạn, vàng Thuộc 50-50 chưa tới hạn, xanh Đã thuộc
chưa tới hạn), bỏ chữ lặp; giữ nhãn hàng + Tổng/gồm từ tự tạo ở dòng
toàn bộ. aria-label/title đọc đầy đủ từng số+nhóm. HOLD deploy #719
bản chữ dài. Không đổi số/thanh/chú thích/FSRS.
Chạy statsLineHtml/statsLineLabel thật trong Node + khóa
placeholder/generated/CI.
"""
from __future__ import annotations
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "frontend/src/content/study/index.html"
CI = ROOT / ".github/workflows/ci.yml"
LESSON_PLACEHOLDER = (
    '<span class="stat-due-num font-semibold" title="0 đến hạn">0</span> · '
    '<span class="stat-waiting-num font-semibold" '
    'title="0 chưa thuộc/quên chưa tới hạn">0</span> · '
    '<span class="stat-half-num font-semibold" '
    'title="0 thuộc 50-50 chưa tới hạn">0</span> · '
    '<span class="stat-known-num font-semibold" '
    'title="0 đã thuộc chưa tới hạn">0</span>'
)
OLD_LONG = "0 đến hạn · 0 chưa thuộc/quên chưa tới hạn"

def _extract_fn(source, name):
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

def test_stats_line_numbers_only_colored_with_full_aria_label():
    study = STUDY.read_text(encoding="utf-8")
    fns = "\n".join(_extract_fn(study, name) for name in (
        "statsLineParts", "statsLineHtml", "statsLineLabel"))
    script = fns + r"""
const assert = require('assert');
assert.strictEqual(
  statsLineHtml({ due: 379, waiting: 33, half: 14, known: 222 }),
  '<span aria-hidden="true">' +
  '<span class="stat-due-num font-semibold" title="379 đến hạn">379</span> · ' +
  '<span class="stat-waiting-num font-semibold" title="33 chưa thuộc/quên chưa tới hạn">33</span> · ' +
  '<span class="stat-half-num font-semibold" title="14 thuộc 50-50 chưa tới hạn">14</span> · ' +
  '<span class="stat-known-num font-semibold" title="222 đã thuộc chưa tới hạn">222</span>' +
  '</span>');
assert.strictEqual(
  statsLineLabel({ due: 409, waiting: 33, half: 16, known: 237 }),
  '409 đến hạn, 33 chưa thuộc/quên chưa tới hạn, ' +
  '16 thuộc 50-50 chưa tới hạn, 237 đã thuộc chưa tới hạn');
assert.strictEqual(
  statsLineLabel({ due: 0, waiting: 0, half: 0, known: 0 }),
  '0 đến hạn, 0 chưa thuộc/quên chưa tới hạn, ' +
  '0 thuộc 50-50 chưa tới hạn, 0 đã thuộc chưa tới hạn');
console.log('ok');
"""
    out = subprocess.run(["node", "-e", script], cwd=ROOT,
        capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stdout + out.stderr
    assert LESSON_PLACEHOLDER in study
    assert OLD_LONG not in study
    assert 'aria-label="Tiến độ bài đã chọn: 0 đến hạn,' in study
    assert 'aria-label="Tiến độ toàn bộ: 0 đến hạn,' in study
    assert "Tổng" in study and "từ gồm từ tự tạo" in study
    for cls, light, dark in (
        ("stat-due-num", "#C93A1D", "#F87171"),
        ("stat-waiting-num", "#475569", "#CBD5E1"),
        ("stat-half-num", "#B45309", "#FBBF24"),
        ("stat-known-num", "#15803D", "#4ADE80"),
    ):
        assert f".{cls} {{ color: {light}; }}" in study, cls
        assert f".dark .{cls} {{ color: {dark}; }}" in study, cls
    for prefix in ("lessonBar", "totalBar"):
        positions = [study.index(f'id="{prefix}{name}"')
                     for name in ("Due", "Waiting", "Half", "Known")]
        assert positions == sorted(positions), prefix
    legend = [study.index(text) for text in (
        ">Đến hạn</span>",
        ">Chưa thuộc/Quên · chưa tới hạn</span>",
        ">Thuộc 50-50 · chưa tới hạn</span>",
        ">Đã thuộc · chưa tới hạn</span>",
    )]
    assert legend == sorted(legend)

def test_progress_stats_numbers_only_generated_and_ci_wiring():
    for rel in ("frontend/index.html", "frontend/content-only/study.html"):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert LESSON_PLACEHOLDER in html, rel
        assert OLD_LONG not in html, rel
        assert "statsLineHtml" in html, rel
    assert "tests/test_progress_stats_order_regression.py" in CI.read_text(encoding="utf-8")
