"""Test routers qua TestClient — service giả từ World (fakes).

Override dependency của app bằng service của World nên không cần
Postgres thật; token JWT ký bằng TEST_SECRET_KEY như World.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.services.auth import AccessClaims, create_access_token
from tests.conftest import solve_captcha, solve_captcha_v1
from tests.world import TEST_SECRET_KEY, USER1, run, seed_basic, utc


class _MgmtSessionStub:
    """Phiên quản lý giả cho require_admin/feedback Manager."""

    info = {}

    def __init__(self, holder):
        self._holder = holder

    async def scalar(self, statement):
        from datetime import datetime, timedelta, timezone
        from app.models import ManagementSession
        now = datetime.now(timezone.utc)
        user = self._holder["user"]
        return ManagementSession(
            user_id=user.id, token_hash="x" * 64,
            role_snapshot=user.role, last_step_up_at=now,
            created_at=now, last_activity_at=now,
            absolute_expires_at=now + timedelta(hours=8),
        )

    async def commit(self):
        pass

    async def refresh(self, row):
        pass

    def add(self, row):
        pass


def _app():
    """Import app lười — để fixture tích hợp Postgres được đặt
    DATABASE_URL trước khi app.config đọc settings lần đầu (xem
    alembic/env.py: settings là singleton, import sớm sẽ đóng băng
    URL .env và làm alembic nối sai DB)."""
    from app.main import app

    return app


def _deps():
    from app.routers import deps as deps_mod

    return deps_mod


def _make_user(w, email, role="user"):
    res = run(
        w.auth.register(email=email, password="MatKhau123!", name="Test", consent=True)
    )
    assert res.user_id is not None
    user = run(w.users.get_by_email(email))
    assert user is not None
    # Xác minh luôn để user dùng được (cổng đăng nhập chặn user chưa
    # xác minh); test cổng xác minh thì đăng ký trực tiếp, không qua
    # helper này.
    token = w.mailer.sent[-1].token
    assert token is not None
    run(w.auth.verify_email(token=token))
    if role != "user":
        user.role = role
        run(w.users.update(user))
    return user


def _token(user, role=None):
    return create_access_token(
        user_id=user.id,
        role=role or user.role,
        secret_key=TEST_SECRET_KEY,
        expires_at=utc(2027, 1, 1),
    )


@pytest.fixture
def client():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    admin = _make_user(w, "admin@example.com", role="admin")
    _app().dependency_overrides[_deps().get_auth_service] = lambda: w.auth
    _app().dependency_overrides[_deps().get_catalog_service] = lambda: w.catalog
    _app().dependency_overrides[_deps().get_word_service] = lambda: w.words_svc
    _app().dependency_overrides[_deps().get_grading_service] = lambda: w.grading
    _app().dependency_overrides[
        _deps().get_study_state_service
    ] = lambda: w.study_state
    _app().dependency_overrides[_deps().get_sync_service] = lambda: w.sync

    async def _me():
        return await w.users.get_by_id(USER1)

    # get_current_user mặc định trả user thường; test admin ghi đè
    # riêng bằng claims admin (require_admin) khi cần.
    async def _current_user():
        return user

    async def _admin_claims():
        return AccessClaims(
            user_id=admin.id,
            roles=["admin"],
            issued_at=utc(2026, 12, 1),
            expires_at=utc(2027, 1, 1),
        )

    _app().dependency_overrides[_deps().get_current_user] = _current_user
    _app().dependency_overrides[_deps().require_admin] = _admin_claims
    with TestClient(_app(), raise_server_exceptions=False) as c:
        c.world = w
        c.user = user
        c.admin = admin
        c.headers.update({"Authorization": f"Bearer {_token(user)}"})
        yield c
    _app().dependency_overrides.clear()


# -- Auth -----------------------------------------------------------------


def test_register_sends_verification_mail():
    w = seed_basic()
    _app().dependency_overrides[_deps().get_auth_service] = lambda: w.auth
    try:
        with TestClient(
            _app(), raise_server_exceptions=False
        ) as c:
            r = c.post(
                "/auth/register",
                json={
                    "username": "new_user",
                    "email": "new@example.com",
                    "password": "MatKhau123!",
                    "name": "New",
                    "captcha": solve_captcha(c),
                    "consent": True,
                    "policy_version": "1.0",
                },
            )
            assert r.status_code == 201, r.text
            assert "xác minh" in r.json()["message"]
            assert len(w.mailer.sent) == 1
            assert w.mailer.sent[0].kind == "verification"
            assert w.mailer.sent[0].email == "new@example.com"
            # Bằng chứng đồng ý được lưu đủ 4 yếu tố (audit pháp lý).
            user = run(w.users.get_by_email("new@example.com"))
            assert user is not None
            rows = run(w.consents.list_by_user(user.id))
            assert len(rows) == 1
            assert rows[0].purpose
            assert rows[0].policy_version == "1.0"
            assert rows[0].consented_at is not None
    finally:
        _app().dependency_overrides.clear()


def test_register_existing_email_422():
    """Email đã tồn tại → 422 với message "Email đã được sử dụng."
    (mã email_taken; anh chốt 2026-12-10) — frontend hiện lỗi rõ,
    giữ dữ liệu form; vẫn gửi email nhắc cho chủ email."""
    w = seed_basic()
    _app().dependency_overrides[_deps().get_auth_service] = lambda: w.auth
    try:
        run(
            w.auth.register(
                email="trung@example.com", password="MatKhau123!", name="T",
                consent=True,
            )
        )
        assert run(w.users.count()) == 1
        with TestClient(
            _app(), raise_server_exceptions=False
        ) as c:
            r = c.post(
                "/auth/register",
                json={
                    "username": "trung_user",
                    "email": "trung@example.com",
                    "password": "MatKhau123!",
                    "name": "Khác",
                    "captcha": solve_captcha(c),
                    "consent": True,
                },
            )
            assert r.status_code == 422, r.text
            assert r.json()["code"] == "email_taken"
            assert r.json()["message"] == "Email đã được sử dụng."
            assert run(w.users.count()) == 1
            # Vừa gửi email nhắc cho chủ email VỪA trả 422.
            assert len(w.mailer.sent) == 2
            assert w.mailer.sent[-1].kind == "account_exists"
            assert w.mailer.sent[-1].email == "trung@example.com"
    finally:
        _app().dependency_overrides.clear()


def test_verify_email_via_router():
    w = seed_basic()
    _app().dependency_overrides[_deps().get_auth_service] = lambda: w.auth
    try:
        run(
            w.auth.register(
                email="verify@example.com", password="MatKhau123!", name="V",
                consent=True,
            )
        )
        token = w.mailer.sent[0].token
        assert token is not None
        with TestClient(
            _app(), raise_server_exceptions=False
        ) as c:
            r = c.get("/auth/verify-email", params={"token": token})
            assert r.status_code == 200, r.text
            assert "xác minh" in r.json()["message"]
            user = run(w.users.get_by_email("verify@example.com"))
            assert user is not None
            assert user.email_verified_at is not None
            # Token rác → 401.
            bad = c.get("/auth/verify-email", params={"token": "rac"})
            assert bad.status_code == 401, bad.text
    finally:
        _app().dependency_overrides.clear()


def test_resend_verification_via_router():
    w = seed_basic()
    _app().dependency_overrides[_deps().get_auth_service] = lambda: w.auth
    try:
        run(
            w.auth.register(
                email="resend@example.com", password="MatKhau123!", name="R",
                consent=True,
            )
        )
        assert len(w.mailer.sent) == 1
        with TestClient(
            _app(), raise_server_exceptions=False
        ) as c:
            r = c.post(
                "/auth/resend-verification",
                json={"email": "resend@example.com"},
            )
            assert r.status_code == 200, r.text
            assert len(w.mailer.sent) == 2
            # Email chưa có tài khoản: vẫn 200, không gửi gì.
            r2 = c.post(
                "/auth/resend-verification",
                json={"email": "khong-co@example.com"},
            )
            assert r2.status_code == 200, r2.text
            assert len(w.mailer.sent) == 2
    finally:
        _app().dependency_overrides.clear()


def test_register_then_login_via_router():
    w = seed_basic()
    _app().dependency_overrides[_deps().get_auth_service] = lambda: w.auth
    try:
        run(
            w.auth.register(
                email="nv@example.com", password="MatKhau123!", name="NV",
                consent=True,
            )
        )
        with TestClient(
            _app(), raise_server_exceptions=False
        ) as c:
            # Chưa xác minh thì đăng nhập bị chặn (401).
            r = c.post(
                "/auth/login",
                json={
                    "email": "nv@example.com",
                    "password": "MatKhau123!",
                    "captcha": solve_captcha(c),
                },
            )
            assert r.status_code == 401, r.text
            assert "chưa xác minh" in r.json()["message"]
            # Bấm link xác minh trong mail xong thì đăng nhập được.
            token = w.mailer.sent[0].token
            assert token is not None
            v = c.get("/auth/verify-email", params={"token": token})
            assert v.status_code == 200, v.text
            r = c.post(
                "/auth/login",
                json={
                    "email": "nv@example.com",
                    "password": "MatKhau123!",
                    "captcha": solve_captcha(c),
                },
            )
            assert r.status_code == 200, r.text
            assert r.json()["access_token"]
    finally:
        _app().dependency_overrides.clear()


def test_login_and_me(client):
    # user đã đăng ký ở fixture → login được, /me trả đúng user.
    r = client.post(
        "/auth/login",
        json={
            "email": "user@example.com",
            "password": "MatKhau123!",
            "captcha": solve_captcha(client),
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"] and body["refresh_token"]
    r = client.get("/auth/me")
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "user@example.com"


def test_me_requires_auth():
    with TestClient(_app(), raise_server_exceptions=False) as c:
        r = c.get("/auth/me")
        assert r.status_code == 401, r.text


# -- Tự xóa tài khoản (audit pháp lý, mục 2) ---------------------------------------


def test_delete_own_account_requires_auth():
    """DELETE /auth/me không token → 401."""
    with TestClient(_app(), raise_server_exceptions=False) as c:
        r = c.request("DELETE", "/auth/me", json={"password": "MatKhau123!"})
        assert r.status_code == 401, r.text


def test_delete_own_account_success_204(client):
    """Có token + mật khẩu đúng → 204, không body; user mất hẳn."""
    w = client.world
    user = client.user
    r = client.request("DELETE", "/auth/me", json={"password": "MatKhau123!"})
    assert r.status_code == 204, r.text
    assert r.content == b""
    assert (
        run(
            w.users.get_by_id(
                user.id, include_deleted=True, include_inactive=True
            )
        )
        is None
    )


def test_delete_own_account_wrong_password_401(client):
    """Có token + mật khẩu sai → 401; tài khoản còn nguyên."""
    r = client.request("DELETE", "/auth/me", json={"password": "sai-mat-khau"})
    assert r.status_code == 401, r.text
    assert run(client.world.users.get_by_id(client.user.id)) is not None


def test_delete_own_account_only_self(client):
    """Token của user B gọi DELETE /auth/me → chỉ B bị xóa, user A
    còn nguyên (chứng minh 'chỉ xóa được chính mình' là tính chất
    cấu trúc, không phải chỉ kiểm tra trong code)."""
    w = client.world
    a = client.user
    b = _make_user(w, "b@example.com")

    async def _current_b():
        return b

    _app().dependency_overrides[_deps().get_current_user] = _current_b
    client.headers.update({"Authorization": f"Bearer {_token(b)}"})
    r = client.request("DELETE", "/auth/me", json={"password": "MatKhau123!"})
    assert r.status_code == 204, r.text
    assert (
        run(
            w.users.get_by_id(
                b.id, include_deleted=True, include_inactive=True
            )
        )
        is None
    )
    assert run(w.users.get_by_id(a.id)) is not None


def test_refresh_and_logout(client):
    r = client.post(
        "/auth/login",
        json={
            "email": "user@example.com",
            "password": "MatKhau123!",
            "captcha": solve_captcha(client),
        },
    )
    refresh = r.json()["refresh_token"]
    r = client.post("/auth/refresh", json={"refresh_token": refresh})
    assert r.status_code == 200, r.text
    new_refresh = r.json()["refresh_token"]
    assert new_refresh != refresh
    r = client.post("/auth/logout", json={"refresh_token": new_refresh})
    assert r.status_code == 204, r.text
    r = client.post("/auth/refresh", json={"refresh_token": new_refresh})
    assert r.status_code == 401, r.text


def test_forgot_reset_flow(client):
    r = client.post(
        "/auth/forgot-password", json={"email": "user@example.com"}
    )
    assert r.status_code == 200, r.text
    token = client.world.mailer.sent[-1].token
    r = client.post(
        "/auth/reset-password",
        json={"token": token, "new_password": "NewMatKhau123!"},
    )
    assert r.status_code == 200, r.text
    r = client.post(
        "/auth/login",
        json={
            "email": "user@example.com",
            "password": "NewMatKhau123!",
            "captcha": solve_captcha(client),
        },
    )
    assert r.status_code == 200, r.text


# -- CAPTCHA --------------------------------------------------------------


def test_captcha_challenge_shape(client):
    import time

    r = client.get("/auth/captcha-challenge")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["parameters"]["algorithm"] == "PBKDF2/SHA-256"
    assert body["parameters"]["salt"]
    assert body["parameters"]["expiresAt"] > int(time.time())
    assert body["signature"]


def test_register_missing_captcha_422(client):
    r = client.post(
        "/auth/register",
        json={"username": "a_user", "email": "a@example.com", "password": "MatKhau123!", "name": "A", "consent": True},
    )
    assert r.status_code == 422, r.text


def test_register_missing_consent_422(client):
    """Thiếu cờ đồng ý thì 422 (audit pháp lý) — kể cả khi captcha đúng."""
    r = client.post(
        "/auth/register",
        json={
            "username": "a_user",
            "email": "a@example.com",
            "password": "MatKhau123!",
            "name": "A",
            "captcha": solve_captcha(client),
        },
    )
    assert r.status_code == 422, r.text


def test_register_consent_false_422(client):
    """Cờ đồng ý False thì 422 — phải tick đồng ý mới đăng ký được."""
    r = client.post(
        "/auth/register",
        json={
            "username": "a_user_2",
            "email": "a@example.com",
            "password": "MatKhau123!",
            "name": "A",
            "captcha": solve_captcha(client),
            "consent": False,
        },
    )
    assert r.status_code == 422, r.text


def test_register_bad_captcha_422(client):
    r = client.post(
        "/auth/register",
        json={
            "username": "a_user_3",
            "email": "a@example.com",
            "password": "MatKhau123!",
            "name": "A",
            "captcha": "khong-phai-base64-hop-le",
            "consent": True,
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


def test_login_valid_captcha_wrong_password_401(client):
    r = client.post(
        "/auth/login",
        json={
            "email": "user@example.com",
            "password": "sai-mat-khau",
            "captcha": solve_captcha(client),
        },
    )
    assert r.status_code == 401, r.text


def test_captcha_replay_rejected(client):
    captcha = solve_captcha(client)
    r = client.post(
        "/auth/register",
        json={
            "username": "a_user_4",
            "email": "a@example.com",
            "password": "MatKhau123!",
            "name": "A",
            "captcha": captcha,
            "consent": True,
        },
    )
    assert r.status_code == 201, r.text
    # Dùng lại đúng lời giải đó cho tài khoản khác → 422.
    r = client.post(
        "/auth/register",
        json={
            "username": "b_user",
            "email": "b@example.com",
            "password": "MatKhau123!",
            "name": "B",
            "captcha": captcha,
            "consent": True,
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


def test_captcha_expired_rejected(client):
    import time

    from altcha import (
        Payload,
        create_challenge,
        derive_key_pbkdf2,
        solve_challenge,
    )

    verifier = _deps().get_captcha_verifier()
    challenge = create_challenge(
        algorithm="PBKDF2/SHA-256",
        cost=5000,
        derive_key=derive_key_pbkdf2,
        hmac_secret=verifier.hmac_secret,
        expires_at=int(time.time()) - 10,
    )
    solution = solve_challenge(challenge, derive_key=derive_key_pbkdf2)
    assert solution is not None
    payload = Payload(challenge, solution).to_base64()
    r = client.post(
        "/auth/register",
        json={
            "username": "a_user_5",
            "email": "a@example.com",
            "password": "MatKhau123!",
            "name": "A",
            "captcha": payload,
            "consent": True,
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


def test_captcha_v1_challenge_shape(client):
    r = client.get("/auth/captcha-challenge-v1")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["algorithm"] == "SHA-256"
    assert body["challenge"]
    assert body["maxNumber"] == 100000
    assert body["salt"]
    assert body["signature"]


def test_register_v1_captcha_201(client):
    r = client.post(
        "/auth/register",
        json={
            "username": "v1_user",
            "email": "v1@example.com",
            "password": "MatKhau123!",
            "name": "V1",
            "captcha": solve_captcha_v1(client),
            "consent": True,
        },
    )
    assert r.status_code == 201, r.text


def test_captcha_v1_replay_rejected(client):
    captcha = solve_captcha_v1(client)
    r = client.post(
        "/auth/register",
        json={
            "username": "v1a",
            "email": "v1a@example.com",
            "password": "MatKhau123!",
            "name": "V1A",
            "captcha": captcha,
            "consent": True,
        },
    )
    assert r.status_code == 201, r.text
    # Dùng lại đúng lời giải đó cho tài khoản khác → 422.
    r = client.post(
        "/auth/register",
        json={
            "username": "v1b",
            "email": "v1b@example.com",
            "password": "MatKhau123!",
            "name": "V1B",
            "captcha": captcha,
            "consent": True,
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


def test_captcha_v1_expired_rejected(client):
    import datetime

    from altcha import (
        PayloadV1,
        create_challenge_v1,
        solve_challenge_v1,
    )

    verifier = _deps().get_captcha_verifier()
    challenge = create_challenge_v1(
        algorithm="SHA-256",
        max_number=100000,
        hmac_key=verifier.hmac_secret,
        expires=datetime.datetime.now(datetime.timezone.utc)
        - datetime.timedelta(seconds=10),
    )
    solution = solve_challenge_v1(challenge)
    assert solution is not None
    data = challenge.to_dict()
    payload = PayloadV1(
        algorithm=data["algorithm"],
        challenge=data["challenge"],
        number=solution.number,
        salt=data["salt"],
        signature=data["signature"],
    ).to_base64()
    r = client.post(
        "/auth/register",
        json={
            "username": "v1c",
            "email": "v1c@example.com",
            "password": "MatKhau123!",
            "name": "V1C",
            "captcha": payload,
            "consent": True,
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


def test_admin_list_users(client):
    r = client.get("/auth/admin/users")
    assert r.status_code == 200, r.text
    assert len(r.json()) == 2


# -- Catalog --------------------------------------------------------------


def test_list_courses(client):
    r = client.get("/catalog/courses")
    assert r.status_code == 200, r.text
    assert {c["code"] for c in r.json()} == {"A1-1", "A2-3", "A2-4"}


def test_get_course_404_shape(client):
    from uuid import uuid4

    r = client.get(f"/catalog/courses/{uuid4()}")
    assert r.status_code == 404, r.text
    assert r.json() == {
        "code": "not_found",
        "message": r.json()["message"],
    }
    assert r.json()["message"]


def test_list_words_in_lesson(client):
    w = client.world
    r = client.get(f"/catalog/lessons/{w.lesson_a1_l1.id}/words")
    assert r.status_code == 200, r.text
    forms = {x["written_form"] for x in r.json()}
    assert "あかるい" in forms


def test_find_word_by_pair(client):
    r = client.get(
        "/catalog/words/by-pair",
        params={"written_form": "高い", "reading": "たかい"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["meaning"] == "cao"


def test_public_full_catalog_no_auth():
    # GET /catalog/full: tải trước đầy đủ 1 lần (§1.1) — không cần
    # đăng nhập, không có dữ liệu cá nhân.
    w = seed_basic()
    _app().dependency_overrides[_deps().get_catalog_service] = (
        lambda: w.catalog
    )
    try:
        with TestClient(
            _app(), raise_server_exceptions=False
        ) as c:
            r = c.get("/catalog/full")  # không header Authorization
            assert r.status_code == 200, r.text
            body = r.json()
            assert set(body) == {
                "courses",
                "lessons",
                "words",
                "occurrences",
                "grammar_points",
                "versions",
            }
            # Cache-delta: versions có đủ 8 nhóm + catalog_version
            # (V11 thêm kanji + foundations, V12 thêm
            # written_characters).
            versions = body["versions"]
            assert set(versions) == {
                "catalog_version",
                "courses",
                "lessons",
                "words",
                "occurrences",
                "grammar_points",
                "kanji",
                "foundations",
                "written_characters",
            }
            assert versions["words"]["count"] == 2
            assert versions["courses"]["count"] == 3
            assert len(body["courses"]) == 3
            assert len(body["lessons"]) == 4
            assert len(body["words"]) == 2
            assert len(body["occurrences"]) == 4
            assert body["grammar_points"] == []
    finally:
        _app().dependency_overrides.clear()


# -- Words ----------------------------------------------------------------


def test_create_custom_word_created(client):
    w = client.world
    r = client.post(
        "/custom-words",
        json={
            "lesson_id": str(w.lesson_a1_l1.id),
            "written_form": "あたらしい",
            "reading": "あたらしい",
            "meaning": "mới",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["kind"] == "created"


def test_create_custom_word_duplicate_returns_dialog(client):
    w = client.world
    run(
        w.words_svc.create_custom_word(
            user_id=client.user.id,
            lesson_id=w.lesson_a1_l1.id,
            written_form="あたらしい",
            reading="あたらしい",
            meaning="mới",
        )
    )
    r = client.post(
        "/custom-words",
        json={
            "lesson_id": str(w.lesson_a1_l2.id),
            "written_form": "あたらしい",
            "reading": "あたらしい",
            "meaning": "mới toanh",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "duplicate_custom"
    assert r.json()["duplicate"]["new_meaning"] == "mới toanh"


def test_create_custom_word_links_same_lesson_kho(client):
    # Đ16 (a1) luật làm lại: POST trùng Kho cùng bài qua router →
    # 200 linked (không phải blocked), occurrence trong bài đã có.
    w = client.world
    r = client.post(
        "/custom-words",
        json={
            "lesson_id": str(w.lesson_a1_l1.id),
            "written_form": "あかるい",
            "reading": "あかるい",
            "meaning": "sáng",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "linked"
    assert r.json()["word"]["id"] == str(w.w_akarui.id)
    # Slim A (giải pháp 1): WordOccurrenceOut đã bỏ `id` — occurrence
    # trong bài đã có được xác nhận qua cặp (lesson_id, word_id).
    assert r.json()["occurrence"]["lesson_id"] == str(w.lesson_a1_l1.id)
    assert r.json()["occurrence"]["word_id"] == str(w.w_akarui.id)


def test_admin_update_kho_word(client):
    w = client.world
    r = client.patch(
        f"/kho/words/{w.w_takai.id}",
        json={
            "written_form": "高い",
            "reading": "たかい",
            "meaning": "cao, đắt",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["meaning"] == "cao, đắt"


# -- Study ----------------------------------------------------------------


def test_grade_word_good_then_reset(client):
    w = client.world
    r = client.post(
        "/study/grade-word",
        json={
            "word_id": str(w.w_takai.id),
            "grade": "good",
            "difficulty": 5.0,
            "stability": 3.0,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["mastery_level"] == "known"
    r = client.get(f"/study/progress/word/{w.w_takai.id}")
    assert r.status_code == 200, r.text
    r = client.delete(f"/study/progress/word/{w.w_takai.id}")
    assert r.status_code == 204, r.text
    r = client.get(f"/study/progress/word/{w.w_takai.id}")
    assert r.status_code == 404, r.text


def test_grade_hard_on_ever_known_rejected(client):
    w = client.world
    from datetime import datetime, timedelta, timezone
    run(
        w.grading.grade_word(
            user_id=client.user.id,
            word_id=w.w_takai.id,
            grade="good",
            difficulty=5.0,
            stability=3.0,
            now=datetime.now(timezone.utc) - timedelta(days=10),
        )
    )
    r = client.post(
        "/study/grade-word",
        json={
            "word_id": str(w.w_takai.id),
            "grade": "hard",
            "difficulty": 5.0,
            "stability": 3.0,
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "grading_rejected"


def test_save_state_partial_update(client):
    r = client.put(
        "/study/states/lesson-A1-1",
        json={"current_word_id": str(client.world.w_takai.id)},
    )
    assert r.status_code == 200, r.text
    assert r.json()["scope_key"] == "lesson-A1-1"
    r = client.put(
        "/study/states/lesson-A1-1", json={"sound_on": True}
    )
    assert r.status_code == 200, r.text
    # Chỉ đổi sound_on — current_word_id giữ nguyên (exclude_unset).
    assert r.json()["current_word_id"] == str(client.world.w_takai.id)
    assert r.json()["sound_on"] is True


# -- Sync -----------------------------------------------------------------


def test_delta_and_full_catalog(client):
    w = client.world
    run(
        w.grading.grade_word(
            user_id=client.user.id,
            word_id=w.w_takai.id,
            grade="good",
            difficulty=5.0,
            stability=3.0,
        )
    )
    r = client.get(
        "/sync/delta", params={"since": "2026-12-01T00:00:00Z"}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["courses"]) == 3
    assert len(body["progress"]) == 1
    # Đ26: reset xong thì full catalog không còn dòng progress đó.
    run(w.grading.reset_progress(user_id=client.user.id, word_id=w.w_takai.id))
    r = client.get("/sync/full")
    assert r.status_code == 200, r.text
    assert r.json()["progress"] == []


# -- Sync push ------------------------------------------------------------

# POST /sync/push — day tien do + trang thai tu cache client len de
# gop (luat moi-hon-thang), tra lai FullCatalog da gop.


def test_sync_push_unauthenticated_401(client):
    # Gỡ ghi đè get_current_user để oauth2_scheme thật chạy.
    overrides = _app().dependency_overrides
    saved = overrides.pop(_deps().get_current_user, None)
    try:
        with TestClient(_app(), raise_server_exceptions=False) as c:
            r = c.post(
                "/sync/push", json={"progress": [], "states": []}
            )
            assert r.status_code == 401, r.text
    finally:
        if saved is not None:
            overrides[_deps().get_current_user] = saved


def test_sync_push_valid_200_and_reload_flow(client):
    w = client.world
    r = client.post(
        "/sync/push",
        json={
            "progress": [
                {
                    "word_id": str(w.w_akarui.id),
                    "mastery_level": "known",
                    "last_marked_at": "2026-12-05T00:00:00Z",
                    "reps": 2,
                    "difficulty": 5.0,
                    "stability": 3.0,
                    "ever_known": True,
                }
            ],
            "states": [
                {
                    "scope_key": "A1-1",
                    "current_word_id": str(w.w_akarui.id),
                    "write_mode": "guide",
                    "updated_at": "2026-12-05T00:00:00Z",
                }
            ],
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["progress"]) == 1
    assert body["progress"][0]["word_id"] == str(w.w_akarui.id)
    assert body["progress"][0]["mastery_level"] == "known"
    assert len(body["study_states"]) == 1
    assert body["study_states"][0]["scope_key"] == "A1-1"
    assert body["study_states"][0]["write_mode"] == "guide"
    # Luong reload: GET /sync/full tra dung du lieu da gop.
    r = client.get("/sync/full")
    assert r.status_code == 200, r.text
    assert len(r.json()["progress"]) == 1
    assert len(r.json()["study_states"]) == 1


def test_sync_push_invalid_422(client):
    w = client.world
    r = client.post(
        "/sync/push",
        json={
            "progress": [
                {
                    "word_id": str(w.w_akarui.id),
                    "mastery_level": "sai",
                    "last_marked_at": "2026-12-05T00:00:00Z",
                }
            ],
            "states": [],
        },
    )
    assert r.status_code == 422, r.text
    r = client.post(
        "/sync/push",
        json={
            "progress": [
                {
                    "word_id": str(w.w_akarui.id),
                    "custom_word_id": str(uuid4()),
                    "mastery_level": "known",
                    "last_marked_at": "2026-12-05T00:00:00Z",
                }
            ],
            "states": [],
        },
    )
    assert r.status_code == 422, r.text
    r = client.post(
        "/sync/push",
        json={
            "progress": [
                {
                    "word_id": str(w.w_akarui.id),
                    "mastery_level": "known",
                }
            ],
            "states": [],
        },
    )
    assert r.status_code == 422, r.text


def test_sync_push_merge_mode_200(client):
    # Q4 (§6.4.1): mode="merge" gop theo tung truong — chi dung cho
    # lan dong bo luc dang nhap qua modal.
    w = client.world
    w.progress_row(
        USER1,
        word=w.w_akarui,
        mastery_level="known",
        last_marked_at=utc(2026, 12, 1),
        reps=7,
        ever_known=True,
    )
    r = client.post(
        "/sync/push",
        json={
            "progress": [
                {
                    "word_id": str(w.w_akarui.id),
                    "mastery_level": "forgotten",
                    "last_marked_at": "2026-12-06T00:00:00Z",
                    "reps": 0,
                    "ever_known": True,
                }
            ],
            "states": [],
            "mode": "merge",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["progress"]) == 1
    # Ngoai le forgotten: reps ve 0 theo ben moi nhat, khong lay MAX 7.
    assert body["progress"][0]["mastery_level"] == "forgotten"
    assert body["progress"][0]["reps"] == 0
    # Mode sai -> 422 (Literal o SyncPushIn).
    r = client.post(
        "/sync/push",
        json={"progress": [], "states": [], "mode": "sai"},
    )
    assert r.status_code == 422, r.text


def test_sync_version_no_auth():
    # GET /sync/version: công khai — kiểm tra nhẹ version Kho trước
    # khi lấy delta, không cần đăng nhập.
    w = seed_basic()
    _app().dependency_overrides[_deps().get_sync_service] = lambda: w.sync
    try:
        with TestClient(
            _app(), raise_server_exceptions=False
        ) as c:
            r = c.get("/sync/version")  # không header Authorization
            assert r.status_code == 200, r.text
            body = r.json()
            assert set(body) == {
                "now",
                "catalog_version",
                "courses",
                "lessons",
                "words",
                "occurrences",
                "grammar_points",
                "kanji",
                "foundations",
                "written_characters",
            }
            assert body["catalog_version"] == "2026-12-01T00:00:00Z"
            assert body["words"] == {
                "version": "2026-12-01T00:00:00Z",
                "count": 2,
            }
            assert body["courses"]["count"] == 3
            assert body["occurrences"]["count"] == 4
            assert body["grammar_points"]["count"] == 0
            assert body["written_characters"]["count"] == 0
    finally:
        _app().dependency_overrides.clear()


def test_catalog_delta_no_auth():
    # GET /catalog/delta: công khai — guest lấy phần thay đổi của
    # Kho, không cần đăng nhập, không có dữ liệu user.
    w = seed_basic()
    _app().dependency_overrides[_deps().get_catalog_service] = (
        lambda: w.catalog
    )
    try:
        with TestClient(
            _app(), raise_server_exceptions=False
        ) as c:
            r = c.get(
                "/catalog/delta",
                params={"since": "2026-12-01T00:00:00Z"},
            )  # không header Authorization
            assert r.status_code == 200, r.text
            body = r.json()
            assert set(body) == {
                "since",
                "now",
                "courses",
                "lessons",
                "words",
                "deleted_word_ids",
                "grammar_points",
                "deleted_grammar_point_ids",
                "occurrences",
                "versions",
            }
            assert "custom_words" not in body
            assert "progress" not in body
            assert "study_states" not in body
            assert body["versions"]["words"]["count"] == 2
            assert (
                body["versions"]["catalog_version"]
                == "2026-12-01T00:00:00Z"
            )
    finally:
        _app().dependency_overrides.clear()


def test_sync_delta_and_full_have_versions(client):
    # GET /sync/delta và /sync/full đều trả versions + các trường
    # delta mới (ngữ pháp, occurrences).
    r = client.get(
        "/sync/delta", params={"since": "2026-12-01T00:00:00Z"}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["versions"]["words"]["count"] == 2
    assert body["grammar_points"] == []
    assert body["deleted_grammar_point_ids"] == []
    assert len(body["occurrences"]) == 4
    r = client.get("/sync/full")
    assert r.status_code == 200, r.text
    assert r.json()["versions"]["courses"]["count"] == 3


# -- Feedback -----------------------------------------------------------

# Router dung require_admin THAT (khong ghi de nhu fixture client
# chung): quyen admin lay tu role trong JWT — user thuong goi
# GET /feedback thi 403, admin thi 200. get_current_user ghi de
# de doc user tu World thay vi Postgres that.


@pytest.fixture
def feedback_client():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    admin = _make_user(w, "admin@example.com", role="admin")
    other = _make_user(w, "other@example.com")
    holder = {"user": user}
    _app().dependency_overrides[_deps().get_auth_service] = lambda: w.auth
    _app().dependency_overrides[_deps().get_feedback_service] = (
        lambda: w.feedback_svc
    )

    async def _current_user():
        return holder["user"]

    _app().dependency_overrides[_deps().get_current_user] = _current_user
    _app().dependency_overrides[
        _deps().get_current_user_fresh
    ] = _current_user

    from app.db import get_session as _get_session
    _app().dependency_overrides[_get_session] = lambda: _MgmtSessionStub(holder)
    with TestClient(_app(), raise_server_exceptions=False) as c:
        c.cookies.set("marubatsu_management_session", "test-session")
        c.world = w
        c.user = user
        c.admin = admin
        c.other = other

        def as_user(u):
            holder["user"] = u
            c.headers.update({"Authorization": f"Bearer {_token(u)}"})

        c.as_user = as_user
        as_user(user)
        yield c
    _app().dependency_overrides.clear()


def _post_feedback(client, **json):
    return client.post("/feedback", json=json)


def test_post_feedback_guest_201(feedback_client):
    client = feedback_client
    # Gỡ ghi đè get_current_user để oauth2_scheme thật chạy — khách
    # không đăng nhập vẫn gửi góp ý được, user_id để trống.
    overrides = _app().dependency_overrides
    saved = overrides.pop(_deps().get_current_user, None)
    try:
        with TestClient(_app(), raise_server_exceptions=False) as c:
            r = c.post(
                "/feedback", json={"type": "bug", "content": "lỗi"}
            )
            assert r.status_code == 201, r.text
            assert r.json()["user_id"] is None
    finally:
        if saved is not None:
            overrides[_deps().get_current_user] = saved


def test_post_feedback_valid_201(feedback_client):
    client = feedback_client
    r = _post_feedback(client, type="bug", content="nút bấm bị lỗi")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["type"] == "bug"
    assert body["content"] == "nút bấm bị lỗi"
    assert body["status"] == "new"
    assert body["admin_reply"] is None
    assert body["user_id"] == str(client.user.id)
    assert body["created_at"] and body["updated_at"]


def test_post_feedback_invalid_422(feedback_client):
    client = feedback_client
    r = _post_feedback(client, type="khong-co", content="x")
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"
    r = _post_feedback(client, type="bug", content="")
    assert r.status_code == 422, r.text
    r = _post_feedback(client, type="bug", content="   ")
    assert r.status_code == 422, r.text
    r = _post_feedback(client, type="bug", content="x" * 5001)
    assert r.status_code == 422, r.text


def test_list_mine_returns_own_only(feedback_client):
    client = feedback_client
    _post_feedback(client, type="bug", content="của tôi")
    client.as_user(client.other)
    _post_feedback(client, type="suggestion", content="của người khác")
    client.as_user(client.user)
    r = client.get("/feedback/mine")
    assert r.status_code == 200, r.text
    assert [x["content"] for x in r.json()] == ["của tôi"]


def test_list_all_as_user_403(feedback_client):
    client = feedback_client
    r = client.get("/feedback")
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


def test_list_all_as_admin_with_filters(feedback_client):
    client = feedback_client
    w = client.world
    run(
        w.feedback_svc.create_feedback(
            client.user.id, type="bug", content="a"
        )
    )
    run(
        w.feedback_svc.create_feedback(
            client.other.id, type="suggestion", content="b"
        )
    )
    client.as_user(client.admin)
    r = client.get("/feedback")
    assert r.status_code == 200, r.text
    assert len(r.json()) == 2
    r = client.get("/feedback", params={"type": "bug"})
    assert [x["content"] for x in r.json()] == ["a"]
    r = client.get(
        "/feedback", params={"user_id": str(client.other.id)}
    )
    assert [x["content"] for x in r.json()] == ["b"]
    r = client.get("/feedback", params={"status": "closed"})
    assert r.json() == []
    r = client.get("/feedback", params={"status": "khong-co"})
    assert r.status_code == 422, r.text


def test_get_feedback_other_user_403_and_missing_404(feedback_client):
    client = feedback_client
    r = _post_feedback(client, type="bug", content="của tôi")
    fid = r.json()["id"]
    client.as_user(client.other)
    r = client.get(f"/feedback/{fid}")
    assert r.status_code == 403, r.text
    client.as_user(client.admin)
    r = client.get(f"/feedback/{fid}")
    assert r.status_code == 200, r.text
    r = client.get(f"/feedback/{uuid4()}")
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"


def test_patch_feedback_admin_then_get(feedback_client):
    client = feedback_client
    r = _post_feedback(client, type="bug", content="lỗi")
    fid = r.json()["id"]
    client.as_user(client.user)
    r = client.patch(
        f"/feedback/{fid}", json={"status": "resolved"}
    )
    assert r.status_code == 403, r.text
    client.as_user(client.admin)
    r = client.patch(
        f"/feedback/{fid}",
        json={"status": "in_progress", "admin_reply": "đang xem"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "in_progress"
    assert r.json()["admin_reply"] == "đang xem"
    r = client.get(f"/feedback/{fid}")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "in_progress"
    assert r.json()["admin_reply"] == "đang xem"
    r = client.patch(f"/feedback/{fid}", json={"status": "khong-co"})
    assert r.status_code == 422, r.text


# -- Kiến thức nền (Kho, admin) ------------------------------------------
# Router dùng require_admin THẬT (không ghi đè như fixture client
# chung): quyền admin lấy từ claims JWT — user thường gọi
# /kho/foundations thì 403, admin thì 200/201. get_auth_service ghi
# đè bằng w.auth (TEST_SECRET_KEY) để get_current_claims giải mã
# được token test; as_user(None) = chưa đăng nhập (401).
#
# Khác cây VM: trên dev require_admin đi qua get_current_claims
# (role trong JWT), KHÔNG qua get_current_user (role trong DB) nên
# holder get_current_user không kiểm được 403 ở đây.


@pytest.fixture
def admin_client():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    admin = _make_user(w, "admin@example.com", role="admin")
    _app().dependency_overrides[_deps().get_auth_service] = lambda: w.auth
    _app().dependency_overrides[_deps().get_catalog_service] = (
        lambda: w.catalog
    )
    holder = {"user": user}

    async def _current_user():
        return holder["user"]

    # require_admin thật kiểm role trong JWT và gọi get_current_user
    # để chặn tài khoản khóa/xóa; ghi đè riêng bước đọc DB bằng user
    # giả trong World, không ghi đè chính require_admin.
    _app().dependency_overrides[_deps().get_current_user] = _current_user
    _app().dependency_overrides[
        _deps().get_current_user_fresh
    ] = _current_user
    from app.db import get_session as _get_session
    _app().dependency_overrides[_get_session] = (
        lambda: _MgmtSessionStub(holder)
    )
    with TestClient(_app(), raise_server_exceptions=False) as c:
        c.cookies.set("marubatsu_management_session", "test-session")
        c.world = w
        c.user = user
        c.admin = admin

        def as_user(u):
            holder["user"] = u or user
            if u is None:
                c.headers.pop("Authorization", None)
            else:
                c.headers.update({"Authorization": f"Bearer {_token(u)}"})

        c.as_user = as_user
        yield c
    _app().dependency_overrides.clear()


def test_foundations_router_admin_and_forbidden(admin_client):
    c = admin_client
    # Chưa đăng nhập -> 401.
    c.as_user(None)
    r = c.get("/kho/foundations")
    assert r.status_code == 401, r.text
    # User thường -> 403 (require_admin thật, role trong holder).
    c.as_user(c.user)
    r = c.get("/kho/foundations")
    assert r.status_code == 403, r.text
    r = c.post(
        "/kho/foundations",
        json={"topic": "nhóm động từ", "content": "nội dung"},
    )
    assert r.status_code == 403, r.text
    # Admin -> 200/201.
    c.as_user(c.admin)
    r = c.post(
        "/kho/foundations",
        json={
            "topic": "nhóm động từ",
            "content": "động từ nhóm 1, 2, 3",
            "example": "食べる",
        },
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    assert r.json()["topic"] == "nhóm động từ"
    r = c.get("/kho/foundations")
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["id"] == fid


def test_foundations_router_update_delete_restore(admin_client):
    c = admin_client
    c.as_user(c.admin)
    r = c.post(
        "/kho/foundations",
        json={"topic": "thể từ điển", "content": "nội dung gốc"},
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    # PATCH chỉ sửa topic — content giữ nguyên.
    r = c.patch(f"/kho/foundations/{fid}", json={"topic": "nhóm động từ"})
    assert r.status_code == 200, r.text
    assert r.json()["topic"] == "nhóm động từ"
    assert r.json()["content"] == "nội dung gốc"
    # PATCH không có thật -> 404.
    r = c.patch(f"/kho/foundations/{uuid4()}", json={"topic": "x"})
    assert r.status_code == 404, r.text
    # Xóa mềm rồi khôi phục.
    r = c.delete(f"/kho/foundations/{fid}")
    assert r.status_code == 200, r.text
    assert r.json()["is_deleted"] is True
    r = c.get("/kho/foundations")
    assert r.json()["total"] == 0, r.text
    r = c.get("/kho/foundations", params={"is_deleted": True})
    assert r.json()["total"] == 1, r.text
    r = c.patch(f"/kho/foundations/{fid}", json={"is_deleted": False})
    assert r.status_code == 200, r.text
    assert r.json()["is_deleted"] is False
    r = c.get("/kho/foundations")
    assert r.json()["total"] == 1, r.text
