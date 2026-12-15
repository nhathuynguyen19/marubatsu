"""Unit Manager chạy CI thật (exact-sequence Postgres ở file riêng)."""

import os
import time

import pytest

from app.permissions import has_permission, permissions_for_role
from app.services.errors import ValidationError
from app.services.manager import ManagerService
from app.services.manager_content import clean_payload, is_sensitive
from app.services.manager_security import (
    decrypt_secret,
    encrypt_secret,
    totp_code,
    verify_totp,
)


def test_permission_matrix_manager_vs_admin():
    assert has_permission("manager", "feedback.reply")
    assert has_permission("manager", "content.kanji.draft.create")
    assert not has_permission("manager", "content.draft.approve")
    assert not has_permission("manager", "role.manager.grant")
    assert not has_permission("manager", "admin.users")
    assert has_permission("admin", "content.draft.approve")
    assert has_permission("admin", "feedback.reply")
    assert permissions_for_role("user") == frozenset()


def test_totp_roundtrip_replay_and_secret_encryption():
    secret = os.urandom(20)
    assert decrypt_secret(encrypt_secret(secret)) == secret
    step = int(time.time()) // 30
    code = totp_code(secret, step)
    assert verify_totp(secret, code) == step
    assert verify_totp(secret, code, last_used_step=step) is None
    assert verify_totp(secret, "000000") in (None, step - 1, step, step + 1)


def test_draft_payload_validation_and_sensitive():
    with pytest.raises(ValidationError):
        clean_payload("vocabulary", "create", {"email": "x@y.z"})
    assert is_sensitive("vocabulary", "soft_delete", {})
    assert is_sensitive("kanji", "update", {"character": "島"})
    assert not is_sensitive("vocabulary", "update", {"meaning": "biển"})


def test_feedback_reply_link_and_plain_text_rules():
    assert ManagerService._validate_reply(
        "Xem https://marubatsu.koyeb.app/study"
    )
    with pytest.raises(ValidationError):
        ManagerService._validate_reply("https://evil.example/x")
    with pytest.raises(ValidationError):
        ManagerService._validate_reply("<script>alert(1)</script>")


def test_migration_v41_chain_and_groups():
    import importlib.util
    from pathlib import Path

    from app.audit_retention import AUDIT_RETENTION_GROUPS

    path = Path(
        "alembic/versions/c41d2e3f4a5b_v41_manager_role.py"
    )
    spec = importlib.util.spec_from_file_location("v41", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.down_revision == "b40c1d2e3f4a"
    # V42 chuông thêm 2 bảng vào groups; V41 là bản lịch sử.
    v41_tables = {t for _d, ts in mod.GROUPS.values() for t in ts}
    now_tables = {t for _d, ts in AUDIT_RETENTION_GROUPS.values()
                  for t in ts}
    assert now_tables - v41_tables == {
        "announcements", "announcement_reads"}
    text = path.read_text()
    assert "ciphertext" in text  # audit che pending_ciphertext
    assert "role IN ('user', 'manager', 'admin')" in text
