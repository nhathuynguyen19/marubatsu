"""Khóa danh mục API trong đặc tả PTTKHTTT/UML khớp router thật."""

import ast
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METHODS = {"get", "post", "put", "patch", "delete"}


def _router_prefix(tree: ast.Module) -> str:
    for node in tree.body:
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
            continue
        func = node.value.func
        if not isinstance(func, ast.Name) or func.id != "APIRouter":
            continue
        for keyword in node.value.keywords:
            if keyword.arg == "prefix" and isinstance(keyword.value, ast.Constant):
                return str(keyword.value.value)
    return ""


def _actual_endpoints() -> Counter[tuple[str, str]]:
    endpoints: Counter[tuple[str, str]] = Counter()
    for path in sorted((ROOT / "app" / "routers").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        prefix = _router_prefix(tree)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call) or not decorator.args:
                    continue
                func = decorator.func
                if not isinstance(func, ast.Attribute) or func.attr not in METHODS:
                    continue
                route = decorator.args[0]
                if isinstance(route, ast.Constant) and isinstance(route.value, str):
                    endpoints[(func.attr.upper(), prefix + route.value)] += 1
    return endpoints


def test_pttkhttt_api_catalog_matches_routers() -> None:
    document = (ROOT / "docs" / "pttkhttt-uml" / "05-api.md").read_text(encoding="utf-8")
    documented = Counter(
        re.findall(r"^\| (GET|POST|PUT|PATCH|DELETE) \| `([^`]+)` \|", document, re.M)
    )
    actual = _actual_endpoints()

    assert documented == actual, (
        f"thiếu trong tài liệu: {sorted((actual - documented).elements())}; "
        f"thừa trong tài liệu: {sorted((documented - actual).elements())}"
    )
    assert f"hiện có {sum(actual.values())} endpoint" in document
