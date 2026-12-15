"""Bug ngoặc thừa CSS nút chấm modal học mini Tra cứu (16/12/2026).

Rule `.mini-grade` từng đóng sớm bằng `}` thừa nên `background:#fff;
color:#1A1A1A;` nằm ngoài rule, nút chấm sáng không được áp nền trắng/
chữ #1A1A1A như ý định (chỉ đúng nhờ mặc định trình duyệt). Khóa:
một rule hợp lệ duy nhất chứa background/color, không còn đoạn
`} background:#fff; color:#1A1A1A; }` ngoài rule, ở cả source lẫn
generated; rule tối `.dark .mini-grade` giữ nguyên.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOOKUP = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend/tra-cuu.html").read_text(encoding="utf-8")
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def _mini_grade_rule(html):
    # Rule gốc `.mini-grade { ... }` (không phải .dark/:focus-visible/--variant).
    m = re.search(r"(?m)^\s*\.mini-grade \{([^}]*)\}", html)
    assert m, "không tìm thấy rule .mini-grade"
    return m.group(1)


def test_mini_grade_rule_contains_background_and_color():
    for html in (LOOKUP, GENERATED):
        rule = _mini_grade_rule(html)
        assert "background:#fff" in rule
        assert "color:#1A1A1A" in rule
        assert "white-space:nowrap" in rule


def test_no_stray_brace_declarations_outside_rule():
    for html in (LOOKUP, GENERATED):
        assert "} background:#fff; color:#1A1A1A; }" not in html


def test_dark_rule_unchanged():
    for html in (LOOKUP, GENERATED):
        assert ".dark .mini-grade { background:#1C1C1E; border-color:#2A2A2A; color:#F5F5F5; }" in html


def test_ci_wiring():
    assert "tests/test_lookup_mini_grade_css_brace_regression.py" in CI
