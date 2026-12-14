"""Regression: khong dinh nghia trung che nhau trong app/.

Trinh tu loi: app/schemas.py co FullCatalogOut/SyncPushProgressIn/
SyncPushStateIn dinh nghia 2 lan (ban sau che ban truoc, sua nham ban
chet thi khong co tac dung) va DeltaOut.versions khai bao trung.
Cung kieu loi cache_control_for dinh nghia trung o
app/security_headers.py (da sua #722). Guard AST nay khoa ca hai:
trung def/class cap module va trung truong annotated trong class.
"""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"


def _duplicates():
    problems = []
    for path in sorted(APP.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        seen = {}
        for node in tree.body:
            if isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                if node.name in seen:
                    problems.append(
                        f"{path.relative_to(APP)}:{node.name} "
                        f"dong {seen[node.name]} va {node.lineno}"
                    )
                seen[node.name] = node.lineno
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            fields = {}
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(
                    stmt.target, ast.Name
                ):
                    name = stmt.target.id
                    if name in fields:
                        problems.append(
                            f"{path.relative_to(APP)}:{node.name}.{name} "
                            f"dong {fields[name]} va {stmt.lineno}"
                        )
                    fields[name] = stmt.lineno
    return problems


def test_no_duplicate_top_level_defs_or_fields():
    assert _duplicates() == []


def test_effective_sync_schemas_keep_fields():
    from app.schemas import (
        DeltaOut,
        FullCatalogOut,
        SyncPushProgressIn,
        SyncPushStateIn,
    )

    # Ban hieu luc cua FullCatalogOut co versions (ban chet khong co).
    assert "versions" in FullCatalogOut.model_fields
    assert "versions" in DeltaOut.model_fields
    assert {"grade", "client_event_id"} <= set(
        SyncPushProgressIn.model_fields
    )
    assert {"sidebar_is_collapsed", "updated_at"} <= set(
        SyncPushStateIn.model_fields
    )
