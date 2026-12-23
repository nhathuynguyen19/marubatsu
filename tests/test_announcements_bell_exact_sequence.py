"""Regression chuông thông báo (Chủ tịch code ngay 21:07 15/12/2026).

Exact-sequence Postgres thật: Manager soạn nháp -> public không đổi ->
Manager publish/hide/restore/discard 403 -> Admin duyệt đăng -> khách/
đăng nhập unread -> đọc từng mục/tất cả/gộp local -> ẩn/khôi phục giữ
reads -> sửa sau đăng -> nháp deploy idempotent -> thu hồi Manager nháp
đóng băng -> xóa tài khoản cascade reads, created_by SET NULL.
Unit: validation Cf/NFC/CTA, permission, migration V42, UI textContent.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import struct
import tempfile
import time
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[1]
TEST_SECRET = "announcements-exact-sequence-secret-123456"
TEST_TOTP_KEY = "announcements-exact-sequence-totp-key-123"
MGMT_COOKIE = "marubatsu_management_session"


# ---------------------------------------------------------------- unit

def test_permission_matrix_announcements():
    from app.permissions import has_permission

    for perm in ("announcement.draft.create",
                 "announcement.draft.edit_own",
                 "announcement.draft.preview"):
        assert has_permission("manager", perm), perm
        assert has_permission("admin", perm), perm
    for perm in ("announcement.publish", "announcement.review",
                 "announcement.hide", "announcement.restore",
                 "announcement.discard", "announcement.edit_published",
                 "announcement.deploy_draft.review"):
        assert not has_permission("manager", perm), perm
        assert has_permission("admin", perm), perm
    assert not has_permission("user", "announcement.draft.create")


def test_validation_cf_nfc_cta_plain_text():
    from app.services.announcements import clean_announcement_fields
    from app.services.errors import ValidationError

    # NFD -> NFC, strip; body giữ xuống dòng.
    out = clean_announcement_fields({
        "category": "feature", "title": "  Tính năng mới  ",
        "summary": "Tóm tắt", "body": "Dòng 1\nDòng 2 <b>không HTML</b>",
        "cta_path": "/study",
    })
    assert out["title"] == "Tính năng mới"
    assert "<b>" in out["body"]  # text thuần, UI escape bằng textContent

    for bad in (
        {"category": "feature", "title": "X\u200bY", "body": "b"},
        {"category": "feature", "title": "Ok", "body": "b\u202e"},
        {"category": "feature", "title": "Ok", "body": "b",
         "cta_path": "//evil.example/x"},
        {"category": "feature", "title": "Ok", "body": "b",
         "cta_path": "https://evil.example/x"},
        {"category": "feature", "title": "Ok", "body": "b",
         "cta_path": "/khong-co-route-nay"},
        {"category": "version", "title": "Ok", "body": "b"},
        {"category": "sai", "title": "Ok", "body": "b"},
        {"category": "feature", "title": "x" * 121, "body": "b"},
        {"category": "feature", "title": "   ", "body": "b"},
    ):
        with pytest.raises(ValidationError):
            clean_announcement_fields(bad)


def test_migration_v42_chain_rls_audit_retention():
    import importlib.util

    from app.audit_retention import AUDIT_RETENTION_GROUPS

    path = ROOT / "alembic/versions/d42e3f4a5b6c_v42_announcements.py"
    spec = importlib.util.spec_from_file_location("v42", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.down_revision == "c41d2e3f4a5b"
    assert mod.GROUPS == AUDIT_RETENTION_GROUPS
    text_src = path.read_text()
    for needle in ("announcements", "announcement_reads",
                   "deploy_ref", 'ondelete="SET NULL"',
                   'ondelete="CASCADE"', "trg_db_audit_",
                   "anon", "authenticated", "service_role",
                   "feedback_reader", "ENABLE ROW LEVEL SECURITY"):
        assert needle in text_src, needle
    tables = {t for _d, ts in AUDIT_RETENTION_GROUPS.values() for t in ts}
    assert {"announcements", "announcement_reads"} <= tables


def test_ui_bell_textcontent_guest_local_version_red():
    js = (ROOT / "frontend/assets/announcements.js").read_text()
    # UI chuông của Giám đốc Thiết kế - Kiệt (#920) + Backend V42.
    for needle in ("announcementBell", "textContent", "9+",
                   "aria-live", "Escape", "/announcements",
                   "mergeGuestReads", "__version"):
        assert needle in js, needle
    # Nội dung thông báo không chèn innerHTML trực tiếp.
    assert ".innerHTML =" not in js or "esc(" in js
    header = (ROOT / "frontend/src/partials/header.html").read_text()
    assert "announcementBell" in header
    layout = (ROOT / "frontend/src/layout.html").read_text()
    assert "announcements.js" in layout
    admin_js = (ROOT / "frontend/assets/announcements-admin.js").read_text()
    assert "/admin/announcements" in admin_js


# ------------------------------------------------------- Postgres thật

@pytest.fixture(scope="module")
def ann_pg_uri():
    pgserver = pytest.importorskip("pgserver")
    tmp = tempfile.mkdtemp(prefix="marubatsu-announcements-")
    server = pgserver.get_server(tmp, cleanup_mode="delete")
    async_uri = server.get_uri().replace(
        "postgresql://", "postgresql+asyncpg://", 1)
    env_keys = ("DATABASE_URL", "SECRET_KEY", "TOTP_ENCRYPTION_KEY")
    old_env = {k: os.environ.get(k) for k in env_keys}
    os.environ["DATABASE_URL"] = async_uri
    os.environ["SECRET_KEY"] = TEST_SECRET
    os.environ["TOTP_ENCRYPTION_KEY"] = TEST_TOTP_KEY
    from app.config import settings
    old = (settings.database_url, settings.secret_key,
           getattr(settings, "totp_encryption_key", None))
    settings.database_url = async_uri
    settings.secret_key = TEST_SECRET
    if hasattr(settings, "totp_encryption_key"):
        settings.totp_encryption_key = TEST_TOTP_KEY
    try:
        from alembic import command
        from alembic.config import Config
        config = Config(str(ROOT / "alembic.ini"))
        config.set_main_option("script_location", str(ROOT / "alembic"))
        command.upgrade(config, "head")
        yield async_uri
    finally:
        settings.database_url, settings.secret_key = old[0], old[1]
        if hasattr(settings, "totp_encryption_key"):
            settings.totp_encryption_key = old[2]
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        server.cleanup()


def _totp(secret: str) -> str:
    normalized = secret.strip().upper().replace(" ", "")
    normalized += "=" * (-len(normalized) % 8)
    key = base64.b32decode(normalized)
    step = int(time.time() // 30)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


class H:
    def __init__(self, client, factory, actors, limiter):
        self.client, self.factory = client, factory
        self.actors, self.limiter = actors, limiter
        self.cookies, self.recovery, self.n = {}, {}, 0

    def req(self, method, path, *, actor=None, body=None, params=None,
            headers=None, cookies=None):
        self.n += 1
        if self.n % 30 == 1:
            self.limiter.reset()
        h = dict(headers or {})
        if actor:
            h["Authorization"] = f"Bearer {self.actors[actor]['token']}"
        ck = cookies if cookies is not None else self.cookies.get(actor, {})
        if ck:
            h["Cookie"] = "; ".join(f"{k}={v}" for k, v in ck.items())
        self.client.cookies.clear()
        return self.client.request(method, path, json=body, params=params,
                                   headers=h)

    def db(self, sql, params=None):
        async def run():
            async with self.factory() as s:
                r = await s.execute(text(sql), params or {})
                rows = [dict(x) for x in r.mappings().all()] \
                    if r.returns_rows else []
                await s.commit()
                return rows
        return asyncio.run(run())

    def management(self, actor):
        if self.cookies.get(actor, {}).get(MGMT_COOKIE):
            return
        r = self.req("POST", "/manager/2fa/enroll/start", actor=actor,
                     body={})
        assert r.status_code in (200, 201), r.text
        secret = r.json()["secret"]
        r = self.req("POST", "/manager/2fa/enroll/confirm", actor=actor,
                     body={"code": _totp(secret)})
        assert r.status_code in (200, 201), r.text
        self.recovery[actor] = list(r.json()["recovery_codes"])
        self.step_up(actor)

    def step_up(self, actor):
        code = self.recovery[actor].pop(0)
        r = self.req("POST", "/manager/session/step-up", actor=actor,
                     body={"code": code})
        assert r.status_code in (200, 201), r.text
        for raw in r.headers.get_list("set-cookie"):
            first = raw.split(";", 1)[0].strip()
            if first.startswith(MGMT_COOKIE + "="):
                self.cookies.setdefault(actor, {})[MGMT_COOKIE] = \
                    first.split("=", 1)[1]
        assert self.cookies[actor][MGMT_COOKIE]


@pytest.fixture()
def h(ann_pg_uri):
    from fastapi.testclient import TestClient

    from app.db import get_session
    from app.main import app
    from app.rate_limit import limiter
    from app.services.auth import DefaultAuthService

    engine = create_async_engine(ann_pg_uri, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    actors = {}
    for key, role, name in (("admin", "admin", "Admin Một"),
                            ("manager", "manager", "Manager Một"),
                            ("manager2", "manager", "Manager Hai"),
                            ("learner", "user", "Người Học")):
        actors[key] = {"id": uuid.uuid4(), "role": role, "name": name,
                       "email": f"{key}.private@example.test"}

    async def seed():
        async with factory() as s:
            tables = (await s.execute(text(
                "SELECT tablename FROM pg_tables WHERE "
                "schemaname='public' AND tablename <> 'alembic_version'"
            ))).scalars().all()
            await s.execute(text(
                "SELECT set_config('app.audit_maintenance','on',true)"))
            quoted = ", ".join(f'"{t}"' for t in tables)
            await s.execute(text(
                f"TRUNCATE {quoted} RESTART IDENTITY CASCADE"))
            for key, a in actors.items():
                await s.execute(text(
                    "INSERT INTO users (id,email,username,password_hash,"
                    "role,name) VALUES (:id,:email,:username,:ph,:role,"
                    ":name)"),
                    {"id": a["id"], "email": a["email"],
                     "username": key, "ph": "x" * 60,
                     "role": a["role"], "name": a["name"]})
            await s.commit()

    asyncio.run(seed())
    auth = DefaultAuthService.__new__(DefaultAuthService)
    # Ký JWT bằng helper thật nếu có, không thì tự ký HS256 cùng secret.
    for a in actors.values():
        a["token"] = _make_token(a)
    client = TestClient(app, raise_server_exceptions=False)
    yield H(client, factory, actors, limiter)
    app.dependency_overrides.pop(get_session, None)
    asyncio.run(engine.dispose())


def _make_token(actor) -> str:
    # Dùng đúng format decode_access_token của app (kiểm trong test chạy).
    from app.services import auth as auth_mod
    for name in ("create_access_token", "issue_access_token",
                 "make_access_token"):
        fn = getattr(auth_mod, name, None)
        if fn:
            try:
                return fn(actor["id"], [actor["role"]])
            except TypeError:
                pass
    import jwt as pyjwt
    now = int(time.time())
    return pyjwt.encode(
        {"sub": str(actor["id"]), "roles": [actor["role"]],
         "role": actor["role"], "iat": now, "exp": now + 3600,
         "type": "access"},
        TEST_SECRET, algorithm="HS256")


def test_exact_sequence_manager_draft_admin_publish_reads(h):
    h.management("manager")
    h.management("admin")
    # Manager soạn nháp -> public không đổi.
    r = h.req("POST", "/admin/announcements", actor="manager", body={
        "category": "feature", "title": "Chuông thông báo mới",
        "summary": "Xem cập nhật", "body": "Nội dung <script>x</script>",
        "cta_path": "/study"})
    assert r.status_code in (200, 201), r.text
    draft = r.json()
    assert draft["status"] == "draft"
    assert "email" not in json.dumps(draft)
    aid = draft["id"]
    # A114 President decision: guest blocked before DB.
    r = h.req("GET", "/announcements")
    assert r.status_code == 401, r.text
    r = h.req("GET", "/announcements/unread-count")
    assert r.status_code == 401, r.text
    r = h.req("GET", "/announcements", actor="learner")
    assert r.status_code == 200 and r.json()["items"] == []
    r = h.req("GET", "/announcements/unread-count", actor="learner")
    assert r.json()["total_published"] == 0
    # Manager gửi chờ duyệt + preview; publish/hide/restore/discard 403.
    r = h.req("POST", f"/admin/announcements/{aid}/submit",
              actor="manager", body={})
    assert r.status_code == 200, r.text
    r = h.req("GET", f"/admin/announcements/{aid}/preview",
              actor="manager")
    assert r.status_code == 200 and r.json()["title"].startswith("Chuông")
    for action in ("publish", "hide", "restore", "discard"):
        r = h.req("POST", f"/admin/announcements/{aid}/{action}",
                  actor="manager", body={"reason": "thử"})
        assert r.status_code == 403, (action, r.text)
    # Manager khác sửa nháp người khác 403.
    h.management("manager2")
    r = h.req("PATCH", f"/admin/announcements/{aid}", actor="manager2",
              body={"title": "Chiếm nháp", "revision": draft["revision"]})
    assert r.status_code == 403, r.text
    # Admin duyệt đăng -> public + unread khách/đăng nhập.
    r = h.req("POST", f"/admin/announcements/{aid}/publish",
              actor="admin", body={})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "published"
    r = h.req("GET", "/announcements", actor="learner")
    assert [i["id"] for i in r.json()["items"]] == [aid]
    etag = r.headers.get("etag")
    assert etag
    r2 = h.req("GET", "/announcements", actor="learner",
               headers={"If-None-Match": etag})
    assert r2.status_code == 304, r2.text
    r = h.req("GET", "/announcements/unread-count", actor="learner")
    assert r.json()["unread_count"] == 1
    # Admin đăng thẳng mục 2.
    r = h.req("POST", "/admin/announcements", actor="admin", body={
        "category": "fix", "title": "Sửa lỗi đồng bộ",
        "body": "Đã sửa.", "publish_now": True})
    assert r.status_code in (200, 201), r.text
    aid2 = r.json()["id"]
    assert r.json()["status"] == "published"
    r = h.req("GET", "/announcements/unread-count", actor="learner")
    assert r.json()["unread_count"] == 2
    # Đọc từng mục idempotent -> 1; gộp local khách (aid2) -> 0.
    for _ in range(2):
        r = h.req("POST", f"/announcements/{aid}/read", actor="learner",
                  body={})
        assert r.status_code == 200, r.text
    assert r.json()["unread_count"] == 1
    r = h.req("POST", "/announcements/merge-reads", actor="learner",
              body={"ids": [aid2, str(uuid.uuid4())]})
    assert r.status_code == 200 and r.json()["unread_count"] == 0, r.text
    # Ẩn -> public/counts giảm; khôi phục giữ reads.
    r = h.req("POST", f"/admin/announcements/{aid}/hide", actor="admin",
              body={"reason": "tạm ẩn"})
    assert r.status_code == 200, r.text
    r = h.req("GET", "/announcements", actor="learner")
    assert [i["id"] for i in r.json()["items"]] == [aid2]
    r = h.req("POST", f"/announcements/{aid}/read", actor="learner",
              body={})
    assert r.status_code == 404, r.text
    r = h.req("POST", f"/admin/announcements/{aid}/restore",
              actor="admin", body={})
    assert r.status_code == 200, r.text
    r = h.req("GET", "/announcements/unread-count", actor="learner")
    assert r.json()["unread_count"] == 0
    # Sửa sau đăng revision conflict + mark unread lại.
    cur = h.req("GET", "/admin/announcements", actor="admin").json()
    row = next(i for i in cur["items"] if i["id"] == aid)
    r = h.req("PATCH", f"/admin/announcements/{aid}", actor="admin",
              body={"title": "Chuông thông báo (cập nhật)",
                    "revision": row["revision"] + 99})
    assert r.status_code == 409, r.text
    r = h.req("PATCH", f"/admin/announcements/{aid}", actor="admin",
              body={"title": "Chuông thông báo (cập nhật)",
                    "revision": row["revision"],
                    "mark_unread_again": True})
    assert r.status_code == 200, r.text
    r = h.req("GET", "/announcements/unread-count", actor="learner")
    assert r.json()["unread_count"] == 1
    # Read-all mốc server.
    r = h.req("POST", "/announcements/read-all", actor="learner", body={})
    assert r.status_code == 200 and r.json()["unread_count"] == 0
    # Nháp deploy idempotent.
    body = {"deploy_ref": "release-abc123", "category": "version",
            "version_label": "1.2.3", "title": "Phiên bản 1.2.3",
            "body": "Cập nhật mới."}
    r1 = h.req("POST", "/admin/announcements/deploy-draft",
               actor="admin", body=body)
    r2 = h.req("POST", "/admin/announcements/deploy-draft",
               actor="admin", body=body)
    assert r1.status_code in (200, 201) and r2.status_code in (200, 201)
    assert r1.json()["id"] == r2.json()["id"]
    assert r1.json()["status"] == "draft"
    # Audit quản trị có actor/diff, không email.
    rows = h.db("SELECT action, summary FROM admin_audit_log "
                "WHERE target_type='announcement'")
    actions = {x["action"] for x in rows}
    assert {"announcement.create", "announcement.publish",
            "announcement.hide", "announcement.restore"} <= actions
    assert "private@example" not in json.dumps(rows, default=str)
    # Xóa tài khoản learner: reads cascade, thông báo nguyên.
    h.db("DELETE FROM users WHERE id=:id",
         {"id": h.actors["learner"]["id"]})
    assert h.db("SELECT count(*) c FROM announcement_reads")[0]["c"] == 0
    assert h.db("SELECT count(*) c FROM announcements")[0]["c"] >= 3


def test_revoked_manager_draft_frozen_admin_can_publish(h):
    h.management("manager")
    h.management("admin")
    r = h.req("POST", "/admin/announcements", actor="manager", body={
        "category": "feature", "title": "Nháp sẽ đóng băng",
        "body": "Nội dung."})
    assert r.status_code in (200, 201), r.text
    aid, rev = r.json()["id"], r.json()["revision"]
    # Thu hồi role trực tiếp DB (luồng role đã có regression riêng).
    h.db("UPDATE users SET role='user' WHERE id=:id",
         {"id": h.actors["manager"]["id"]})
    r = h.req("PATCH", f"/admin/announcements/{aid}", actor="manager",
              body={"title": "Sửa sau thu hồi", "revision": rev})
    assert r.status_code == 403, r.text
    r = h.req("POST", f"/admin/announcements/{aid}/publish",
              actor="admin", body={})
    assert r.status_code == 200, r.text
    rows = h.db("SELECT summary FROM admin_audit_log WHERE "
                "action='announcement.publish'")
    assert any("creator_revoked" in json.dumps(x, default=str)
               for x in rows)
