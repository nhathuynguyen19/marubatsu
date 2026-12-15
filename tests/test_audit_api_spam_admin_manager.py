"""Audit API spam đợt 6 — Admin/Manager/chuông/2FA (Chủ tịch
22:12 15/12/2026).

Exact-sequence các đường lọt sau đợt 0-5:
- 2FA enroll-confirm bỏ qua khóa step-up (dò mã 6 số vô hạn),
  enroll-start xoay secret + audit không trần.
- POST /admin/cache/reload tải lại toàn bộ RAM cache không trần
  riêng (chỉ giới hạn chung 50/phút/IP).
- Manager tạo/sửa nháp không trần ghi (submit đã có 60/giờ);
  đổi trạng thái góp ý cùng trạng thái + đánh dấu thông báo đã
  đọc vẫn ghi DB/audit.
- Chuông: submit thiếu rate ghi quản trị, update không đổi vẫn
  tăng revision + audit (etag churn), deploy-draft trùng vẫn
  tính lượt (và tạo mới tính 2 lượt).
- Máy tin cậy/phiên: revoke-all/close/revoke-device lặp vẫn
  audit + notify; current_session commit DB mỗi request.
- Abuse-alert review lặp vẫn commit.
Không spam production: fake session/service, dữ liệu giả.
"""

from __future__ import annotations

import base64
import json
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from tests.world import run

NOW = datetime.now(timezone.utc)

def _require_manager_bell():
    # Release-thử trên main chưa có Manager/chuông/2FA: skip rõ lý do,
    # tự chạy lại khi các service này deploy.
    pytest.importorskip("app.services.manager_security")
    pytest.importorskip("app.services.manager")
    pytest.importorskip("app.services.announcements")



class FakeSession:
    def __init__(self, *, by_id=None, scalar_value=None,
                 rowcount=0):
        self.by_id = by_id or {}
        self.scalar_value = scalar_value
        self.rowcount = rowcount
        self.added = []
        self.commits = 0
        self.info = {}

    async def get(self, model, key):
        return self.by_id.get(key)

    async def scalar(self, stmt):
        return self.scalar_value

    async def scalars(self, stmt):
        return SimpleNamespace(all=lambda: [])

    def add(self, row):
        self.added.append(row)

    async def flush(self):
        pass

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass

    async def refresh(self, row):
        pass

    async def execute(self, stmt):
        return SimpleNamespace(rowcount=self.rowcount)

    @property
    def audits(self):
        return [r for r in self.added
                if type(r).__name__ == "AdminAuditLog"]


def _user(role="manager"):
    return SimpleNamespace(
        id=uuid.uuid4(), role=role, name="QA giả",
        username="qa-gia", is_deleted=False, is_activated=True)


def test_enroll_confirm_respects_lockout():
    _require_manager_bell()
    from app.services.errors import RateLimitedError
    from app.services.manager_security import (
        ManagerSecurityService, encrypt_secret)

    user = _user()
    cred = SimpleNamespace(
        user_id=user.id, enabled_at=None,
        pending_ciphertext=encrypt_secret(b"x" * 20),
        pending_expires_at=NOW + timedelta(minutes=5),
        locked_until=NOW + timedelta(minutes=10),
        failed_attempts=0, secret_ciphertext=None,
        last_used_step=None)
    session = FakeSession(by_id={user.id: cred})
    svc = ManagerSecurityService(session)
    with pytest.raises(RateLimitedError):
        run(svc.enroll_confirm(user, "123456"))
    # Không đếm thêm lần sai, không audit, không commit khi khóa.
    assert cred.failed_attempts == 0
    assert session.audits == [] and session.commits == 0


def test_enroll_start_rate_limited_per_user():
    _require_manager_bell()
    from app.services.errors import RateLimitedError
    from app.services.manager_security import ManagerSecurityService

    user = _user()
    cred = SimpleNamespace(
        user_id=user.id, enabled_at=None, pending_ciphertext=None,
        pending_expires_at=None, locked_until=None,
        failed_attempts=0)
    session = FakeSession(by_id={user.id: cred})
    svc = ManagerSecurityService(session)
    for _ in range(10):
        out = run(svc.enroll_start(user))
        assert out["secret"]
    with pytest.raises(RateLimitedError):
        run(svc.enroll_start(user))
    # User khác không bị khóa oan.
    other = _user()
    session.by_id[other.id] = SimpleNamespace(
        user_id=other.id, enabled_at=None, pending_ciphertext=None,
        pending_expires_at=None, locked_until=None,
        failed_attempts=0)
    assert run(svc.enroll_start(other))["secret"]


def _fake_jwt(user_id):
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": str(user_id)}).encode()
    ).decode().rstrip("=")
    return f"eyJhbGciOiJIUzI1NiJ9.{payload}.sig"


def test_admin_cache_reload_rate_limited_per_admin():
    from fastapi.testclient import TestClient

    from app.db import get_session
    from app.main import app
    from app.routers import deps as deps_mod
    from app.services.auth import AccessClaims

    admin = _user("admin")
    calls = []
    group = SimpleNamespace(version=NOW, count=1)
    versions = SimpleNamespace(catalog_version=NOW, **{
        name: group for name in (
            "courses", "lessons", "words", "occurrences",
            "grammar_points", "kanji", "foundations",
            "written_characters")})

    class FakeCatalog:
        async def reload_cache(self):
            calls.append(1)
            return SimpleNamespace(counts={"words": 1},
                                   total_seconds=0.01)

        async def get_versions(self):
            return versions

    async def _claims():
        return AccessClaims(
            user_id=admin.id, roles=["admin"], issued_at=NOW,
            expires_at=NOW + timedelta(days=1))

    app.dependency_overrides[deps_mod.require_admin] = _claims
    app.dependency_overrides[deps_mod.get_catalog_service] = (
        lambda: FakeCatalog())
    app.dependency_overrides[get_session] = lambda: FakeSession()
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            headers = {
                "Authorization": f"Bearer {_fake_jwt(admin.id)}"}
            for _ in range(5):
                r = client.post("/admin/cache/reload",
                                headers=headers)
                assert r.status_code == 200, r.text
            r = client.post("/admin/cache/reload", headers=headers)
            assert r.status_code == 429, r.text
            assert r.json()["code"] == "rate_limited"
            assert len(calls) == 5
    finally:
        app.dependency_overrides.clear()


def test_manager_draft_create_rate_limited():
    _require_manager_bell()
    from app.services import manager as manager_mod
    from app.services.errors import RateLimitedError
    from app.services.manager import ManagerService

    owner = _user()
    manager_mod._rate[("draft_write", owner.id)] = [
        time.time()] * 60
    svc = ManagerService(FakeSession(), content=None)
    with pytest.raises(RateLimitedError):
        run(svc.create_draft(owner, "Nháp giả", []))


def test_feedback_same_status_and_notification_read_noop():
    _require_manager_bell()
    from app.services.manager import ManagerService

    actor = _user()
    feedback = SimpleNamespace(
        id=uuid.uuid4(), type="other", content="góp ý giả",
        status="new", page="/study", context_type=None,
        context_id=None, user_id=None, admin_reply=None,
        reply_visibility=None, reply_withdrawn_at=None,
        reply_updated_at=None, created_at=NOW, updated_at=NOW)
    note = SimpleNamespace(
        id=uuid.uuid4(), user_id=actor.id, read_at=NOW)
    session = FakeSession(by_id={feedback.id: feedback,
                                 note.id: note})
    svc = ManagerService(session, content=None)
    out = run(svc.update_feedback_status(
        actor, feedback.id, "new", "giữ nguyên"))
    assert out["status"] == "new"
    out = run(svc.mark_notification_read(actor, note.id))
    assert out["read_at"] == NOW
    assert session.commits == 0 and session.audits == []


def _announcement(**kw):
    base = dict(
        id=uuid.uuid4(), category="feature", title="Tiêu đề giả",
        summary=None, body="Nội dung giả", version_label=None,
        cta_path=None, published_at=None, revision=3,
        status="draft", source="manual", deploy_ref=None,
        created_by=None, submitted_at=None, hidden_at=None,
        discarded_at=None, created_at=NOW, updated_at=NOW)
    base.update(kw)
    return SimpleNamespace(**base)


def test_announcement_update_noop_and_submit_rate():
    _require_manager_bell()
    from app.services import announcements as ann_mod
    from app.services.announcements import AnnouncementService
    from app.services.errors import RateLimitedError

    actor = _user("admin")
    row = _announcement(created_by=actor.id)
    session = FakeSession(by_id={row.id: row, actor.id: actor})
    svc = AnnouncementService(session)
    out = run(svc.update(
        actor=actor, announcement_id=row.id,
        data={"title": "Tiêu đề giả", "body": "Nội dung giả"}))
    assert out["revision"] == 3 and row.revision == 3
    assert session.commits == 0 and session.audits == []
    # Submit phải qua cùng trần ghi quản trị 60/giờ/user.
    ann_mod._write_buckets[str(actor.id)] = deque(
        [time.monotonic()] * 60)
    with pytest.raises(RateLimitedError):
        run(svc.submit(actor=actor, announcement_id=row.id))
    assert row.status == "draft" and row.revision == 3


def test_deploy_draft_existing_idempotent_no_rate():
    _require_manager_bell()
    from app.services import announcements as ann_mod
    from app.services.announcements import AnnouncementService

    actor = _user("admin")
    existing = _announcement(
        created_by=actor.id, source="deploy",
        deploy_ref="deploy-gia-1", category="version",
        version_label="v-gia")
    session = FakeSession(by_id={actor.id: actor},
                          scalar_value=existing)
    ann_mod._write_buckets[str(actor.id)] = deque(
        [time.monotonic()] * 59)
    svc = AnnouncementService(session)
    data = {"category": "version", "title": "Tiêu đề giả",
            "body": "Nội dung giả", "version_label": "v-gia",
            "deploy_ref": "deploy-gia-1"}
    for _ in range(3):
        out = run(svc.create_deploy_draft(actor=actor, data=data))
        assert out["id"] == str(existing.id)
    assert len(ann_mod._write_buckets[str(actor.id)]) == 59
    assert session.commits == 0 and session.audits == []


def test_revoke_close_repeat_noop_no_audit_notify():
    _require_manager_bell()
    from app.services.manager_security import ManagerSecurityService

    user = _user()
    device = SimpleNamespace(
        id=uuid.uuid4(), user_id=user.id, revoked_at=NOW,
        revoke_reason="revoked_by_owner")
    session = FakeSession(by_id={device.id: device},
                          scalar_value=0, rowcount=0)
    svc = ManagerSecurityService(session)
    run(svc.revoke_all_trusted_devices(user))
    run(svc.close_session(user, None))
    run(svc.revoke_trusted_device(user, device.id))
    assert session.commits == 0
    assert session.added == []  # không audit, không notify


def test_current_session_throttles_activity_commit():
    _require_manager_bell()
    from app.services.manager_security import ManagerSecurityService

    user = _user()
    row = SimpleNamespace(
        id=uuid.uuid4(), user_id=user.id, revoked_at=None,
        role_snapshot="manager",
        absolute_expires_at=NOW + timedelta(hours=1),
        last_activity_at=NOW - timedelta(seconds=5),
        last_step_up_at=NOW)
    session = FakeSession(scalar_value=row)
    svc = ManagerSecurityService(session)
    assert run(svc.current_session(user, "token-gia")) is row
    assert session.commits == 0


def test_abuse_review_repeat_noop():
    from app.routers.admin import review_abuse_alert

    alert = SimpleNamespace(id=uuid.uuid4(), reviewed=True)
    session = FakeSession(by_id={alert.id: alert})
    claims = SimpleNamespace(user_id=uuid.uuid4())
    out = run(review_abuse_alert(alert.id, claims, session))
    assert out == {"id": str(alert.id), "reviewed": True}
    assert session.commits == 0
