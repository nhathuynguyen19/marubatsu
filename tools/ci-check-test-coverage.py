"""CI test-coverage accounting (A113 stage-0 guardrails).

Every tests/test_*.py file must be either:
  - listed in .github/workflows/ci.yml (run by CI), or
  - quarantined in tests/ci-quarantine.txt with reason/owner/expiry/task.

Quarantine line format (pipe-separated):
  tests/test_x.py | reason | owner | YYYY-MM-DD expiry | task-id

Expired or malformed quarantine entries fail. This prevents new test
files from silently never running in CI.
"""
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CI = ROOT / ".github" / "workflows" / "ci.yml"
QUARANTINE = ROOT / "tests" / "ci-quarantine.txt"


def parse_quarantine(text: str, today: date) -> tuple[set[str], list[str]]:
    paths: set[str] = set()
    errors: list[str] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 5 or not all(parts):
            errors.append(f"quarantine line {lineno}: expected 5 pipe-separated fields")
            continue
        path, _reason, _owner, expiry, _task = parts
        try:
            exp = date.fromisoformat(expiry)
        except ValueError:
            errors.append(f"quarantine line {lineno}: bad expiry {expiry!r}")
            continue
        if exp < today:
            errors.append(f"quarantine line {lineno}: {path} expired {expiry}")
        if path in paths:
            errors.append(f"quarantine line {lineno}: duplicate {path}")
        paths.add(path)
    return paths, errors


def check(root: Path = ROOT, today: date | None = None) -> list[str]:
    today = today or date.today()
    all_tests = {f"tests/{p.name}" for p in (root / "tests").glob("test_*.py")}
    ci_text = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    listed = set(re.findall(r"tests/test_[a-z0-9_]+\.py", ci_text))
    qfile = root / "tests" / "ci-quarantine.txt"
    quarantined, errors = parse_quarantine(
        qfile.read_text(encoding="utf-8") if qfile.exists() else "", today
    )
    for path in sorted(all_tests - listed - quarantined):
        errors.append(f"not run by CI and not quarantined: {path}")
    for path in sorted(quarantined - all_tests):
        errors.append(f"quarantined file does not exist: {path}")
    for path in sorted(listed & quarantined):
        errors.append(f"both run by CI and quarantined: {path}")
    print(
        f"test files={len(all_tests)} ci-listed={len(listed & all_tests)} "
        f"quarantined={len(quarantined)} accounted={len((listed | quarantined) & all_tests)}"
    )
    return errors


if __name__ == "__main__":
    errs = check()
    for e in errs:
        print(f"ERROR: {e}", file=sys.stderr)
    sys.exit(1 if errs else 0)
