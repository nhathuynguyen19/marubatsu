"""Regression Admin giai đoạn A: audit log V30 + form đủ trường V27/V28."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_sanitize_summary_drops_secrets_and_truncates():
    from app.services.audit import sanitize_summary

    out = sanitize_summary({
        "topic": "x" * 300, "password": "p", "access_token": "t",
        "api_secret": "s", "tags": ["a"] * 30, "role": "admin",
    })
    assert "password" not in out and "access_token" not in out
    assert "api_secret" not in out
    assert len(out["topic"]) == 200 and len(out["tags"]) == 20
    assert out["role"] == "admin"


def test_migration_v30_chains_after_v29():
    text = (ROOT / "alembic/versions/d30e1f2a3b4c_v30_admin_audit_log.py").read_text()
    assert 'revision = "d30e1f2a3b4c"' in text
    assert 'down_revision = "c9d0e1f2a3b4"' in text
    assert "admin_audit_log" in text and "drop_table" in text


def test_audit_endpoint_admin_only_and_hooks_present():
    admin = (ROOT / "app/routers/admin.py").read_text()
    assert '"/audit-log"' in admin and "require_admin" in admin
    for rel, actions in [
        ("app/routers/foundations.py", ["foundation.create", "foundation.update", "foundation.delete"]),
        ("app/routers/catalog.py", ["grammar.create", "grammar.update"]),
        ("app/routers/feedback.py", ["feedback.update"]),
        ("app/routers/auth.py", ["user.create", "user.role", "user.delete", "user.activated"]),
    ]:
        text = (ROOT / rel).read_text()
        for action in actions:
            assert action in text, (rel, action)


def test_admin_forms_have_v27_v28_fields():
    text = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")
    for field_id in [
        "gMeaningVi", "gFormula", "gNotes", "gTags", "gSortOrder",
        "gSearchKeywords", "gSourceTitle", "gSourceUrl",
        "editGMeaningVi", "editGFormula", "editGNotes", "editGTags",
        "fGroupName", "fSlug", "fSummary", "fTags", "fLevel",
        "fSortOrder", "fSearchKeywords",
        "editFGroupName", "editFSlug", "editFSummary", "editFTags",
        "editFLevel", "editFSortOrder", "editFSearchKeywords",
    ]:
        assert f'id="{field_id}"' in text, field_id
    assert "grammarExtra('editG')" in text and "grammarExtra('g')" in text
    assert "foundationExtra('editF')" in text and "foundationExtra('f')" in text
    assert "nằm cố định" not in text
