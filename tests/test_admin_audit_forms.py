"""Admin giai đoạn A: audit log + xóa mềm ngữ pháp + form V27/V28."""

from __future__ import annotations

import pathlib
from uuid import uuid4

from app.models import AdminAuditLog
from tests.world import run, seed_basic

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_foundation_create_update_delete_ghi_audit():
    w = seed_basic()
    actor = uuid4()
    row = run(w.catalog.create_foundation(
        is_admin=True, actor_id=actor, topic="nhóm động từ",
        content="nội dung", group_name="Động từ", slug="nhom-dong-tu",
        summary="tóm tắt", tags=["dong-tu"], level="A1",
        sort_order=3, search_keywords="godan",
    ))
    assert row.group_name == "Động từ" and row.level == "A1"
    run(w.catalog.update_foundation(
        foundation_id=row.id, is_admin=True, actor_id=actor,
        summary="tóm tắt mới",
    ))
    run(w.catalog.delete_foundation(
        foundation_id=row.id, is_admin=True, actor_id=actor,
    ))
    logs = [x for x in w.session.added
            if isinstance(x, AdminAuditLog)]
    assert [x.action for x in logs] == ["create", "update", "delete"]
    assert all(x.actor_id == actor for x in logs)
    assert all(x.entity_type == "foundation" for x in logs)
    assert "summary" in logs[1].details["fields"]


def test_grammar_delete_mem_va_audit():
    w = seed_basic()
    actor = uuid4()
    point = w.grammar_point(w.lesson_a1_l1, "Thể て")
    row = run(w.catalog.delete_grammar_point(
        point.id, actor_id=actor,
    ))
    assert row.is_deleted is True
    logs = [x for x in w.session.added
            if isinstance(x, AdminAuditLog)]
    assert len(logs) == 1
    assert logs[0].action == "delete"
    assert logs[0].entity_type == "grammar_point"


def test_admin_ui_form_audit_tab():
    html = (ROOT / "frontend/src/content/admin/index.html").read_text()
    for token in [
        'data-tab="audit"', 'id="tab-audit"', "adminListAuditLogs",
        'id="gMeaningVi"', 'id="gFormula"', 'id="gNotes"',
        'id="editGTags"', 'id="editGSearchKeywords"',
        'id="fGroup"', 'id="fSlug"', 'id="fSummary"', 'id="fLevel"',
        'id="editFTags"', 'id="foundationSearchInput"',
        "grammarPayload", "foundationPayload", "examples_list",
    ]:
        assert token in html, token
    auth = (ROOT / "frontend/assets/auth.js").read_text()
    assert "/admin/audit-logs" in auth
    admin_router = (ROOT / "app/routers/admin.py").read_text()
    assert '"/audit-logs"' in admin_router
    assert "require_admin" in admin_router
