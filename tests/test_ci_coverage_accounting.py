"""A113: CI test-coverage accounting discipline."""
import importlib.util
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "ci_check", ROOT / "tools" / "ci-check-test-coverage.py"
)
ci_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci_check)


def test_every_test_file_accounted_for():
    assert ci_check.check(ROOT, today=date(2026, 12, 20)) == []


def test_expired_quarantine_fails():
    _paths, errors = ci_check.parse_quarantine(
        "tests/test_x.py | reason | owner | 2020-01-01 | A113\n",
        today=date(2026, 12, 20),
    )
    assert any("expired" in e for e in errors)


def test_malformed_quarantine_fails():
    _paths, errors = ci_check.parse_quarantine(
        "tests/test_x.py | only-two\n", today=date(2026, 12, 20)
    )
    assert errors
