"""Regression: thứ tự dòng số liệu tiến độ khớp thanh/chú thích.

Chủ tịch chốt 23:05 14/12/2026: Đến hạn → Chưa thuộc/Quên chưa tới
hạn → Thuộc 50-50 chưa tới hạn → Đã thuộc chưa tới hạn; dòng Tiến độ
toàn bộ giữ Tổng gồm từ tự tạo ở cuối. Không đổi số/màu/thanh/FSRS.
Chạy statsLine thật trong Node + khóa placeholder/generated/CI.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "frontend/src/content/study/index.html"
CI = ROOT / ".github/workflows/ci.yml"

LESSON_PLACEHOLDER = (
    "0 đến hạn · 0 chưa thuộc/quên chưa tới hạn · "
    "0 thuộc 50-50 chưa tới hạn · 0 đã thuộc chưa tới hạn"
)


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


def test_stats_line_order_matches_bar_and_legend():
    study = STUDY.read_text(encoding="utf-8")
    fn = _extract_fn(study, "statsLine")
    script = fn + r"""
const assert = require('assert');
// Fixture exact #711: toàn bộ due 409/waiting 33/half 16/known 237;
// bài đã chọn due 379/waiting 33/half 14/known 222.
assert.strictEqual(
  statsLine({ due: 409, waiting: 33, half: 16, known: 237 }),
  '409 đến hạn · 33 chưa thuộc/quên chưa tới hạn · ' +
  '16 thuộc 50-50 chưa tới hạn · 237 đã thuộc chưa tới hạn');
assert.strictEqual(
  statsLine({ due: 379, waiting: 33, half: 14, known: 222 }),
  '379 đến hạn · 33 chưa thuộc/quên chưa tới hạn · ' +
  '14 thuộc 50-50 chưa tới hạn · 222 đã thuộc chưa tới hạn');
assert.strictEqual(
  statsLine({ due: 0, waiting: 0, half: 0, known: 0 }),
  '0 đến hạn · 0 chưa thuộc/quên chưa tới hạn · ' +
  '0 thuộc 50-50 chưa tới hạn · 0 đã thuộc chưa tới hạn');
console.log('ok');
"""
    out = subprocess.run(
        ["node", "-e", script], cwd=ROOT,
        capture_output=True, text=True, timeout=30,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    # Placeholder ban đầu (trước JS) cùng thứ tự; Tổng ở cuối dòng toàn bộ.
    assert LESSON_PLACEHOLDER in study
    assert LESSON_PLACEHOLDER + " · Tổng" in study
    # Thứ tự thanh + chú thích giữ nguyên: Due → Waiting → Half → Known.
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


def test_progress_stats_order_generated_and_ci_wiring():
    for rel in ("frontend/index.html", "frontend/content-only/study.html"):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert LESSON_PLACEHOLDER in html, rel
        assert "chưa thuộc/quên chưa tới hạn" in html, rel
    assert "tests/test_progress_stats_order_regression.py" in CI.read_text(
        encoding="utf-8")
