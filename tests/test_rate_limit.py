"""Test chặn spam request (slowapi) cho 4 endpoint auth + 2 endpoint nặng.

Mỗi test bắt đầu với bộ đếm sạch (conftest reset trước mỗi test).
Dùng email khác nhau cho mỗi lần gọi để không dính khóa theo email
của Đ14 (5 lần sai liên tiếp khóa 15 phút) — test này chỉ kiểm tra
lớp chặn theo IP của slowapi.

Test endpoint nặng dùng service giả từ World (fakes) qua override —
không cần Postgres thật, giống test_routers.py.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app.rate_limit import _sync_user_key
from app.services.auth import create_access_token
from tests.conftest import solve_captcha
from tests.world import TEST_SECRET_KEY, run, seed_basic, utc


def _app():
    """Import app lười — như test_routers.py: fixture tích hợp Postgres
    phải đặt DATABASE_URL trước khi app.config đọc settings lần đầu."""
    from app.main import app

    return app


def _deps():
    from app.routers import deps as deps_mod

    return deps_mod


@pytest.fixture
def client():
    w = seed_basic()
    _app().dependency_overrides[_deps().get_auth_service] = lambda: w.auth
    try:
        with TestClient(_app(), raise_server_exceptions=False) as c:
            yield c
    finally:
        _app().dependency_overrides.clear()


def _assert_blocked(response) -> None:
    """Lần gọi quá giới hạn: 429, đúng định dạng lỗi của app, có Retry-After."""
    assert response.status_code == 429, response.text
    body = response.json()
    assert body["code"] == "rate_limited"
    assert "15 phút" in body["message"]
    assert response.headers.get("Retry-After") == "900"


def _assert_heavy_blocked(response) -> None:
    """Lần gọi quá giới hạn nặng (10/phút): 429 + Retry-After 60 giây."""
    assert response.status_code == 429, response.text
    body = response.json()
    assert body["code"] == "rate_limited"
    assert "1 phút" in body["message"]
    assert response.headers.get("Retry-After") == "60"


def _make_user(w, email):
    """Tạo user đã xác minh trong World giả (mẫu test_routers.py)."""
    res = run(w.auth.register(email=email, password="password123", name="Test", consent=True))
    assert res.user_id is not None
    user = run(w.users.get_by_email(email))
    assert user is not None
    token = w.mailer.sent[-1].token
    assert token is not None
    run(w.auth.verify_email(token=token))
    return user


def _token(user, role=None):
    """JWT thật cho user (mẫu test_routers.py) — key_func đọc sub từ token này."""
    return create_access_token(
        user_id=user.id,
        role=role or user.role,
        secret_key=TEST_SECRET_KEY,
        expires_at=utc(2027, 1, 1),
    )


def test_login_limited_after_5(client):
    for i in range(5):
        r = client.post(
            "/auth/login",
            json={
                "email": f"spam{i}@example.com",
                "password": "wrong-password",
                "captcha": solve_captcha(client),
            },
        )
        assert r.status_code == 401, r.text
    _assert_blocked(
        client.post(
            "/auth/login",
            json={
                "email": "spam5@example.com",
                "password": "wrong-password",
                "captcha": solve_captcha(client),
            },
        )
    )


def test_register_limited_after_5(client):
    for i in range(5):
        r = client.post(
            "/auth/register",
            json={
                "username": f"new{i}",
                "email": f"new{i}@example.com",
                "password": "password123",
                "name": "New",
                "captcha": solve_captcha(client),
                "consent": True,
            },
        )
        assert r.status_code == 201, r.text
    _assert_blocked(
        client.post(
            "/auth/register",
            json={
                "username": "new5",
                "email": "new5@example.com",
                "password": "password123",
                "name": "New",
                "captcha": solve_captcha(client),
                "consent": True,
            },
        )
    )


def test_forgot_password_limited_after_3(client):
    for i in range(3):
        r = client.post(
            "/auth/forgot-password", json={"email": f"user{i}@example.com"}
        )
        assert r.status_code == 200, r.text
    _assert_blocked(
        client.post("/auth/forgot-password", json={"email": "user3@example.com"})
    )


def test_other_endpoints_not_limited(client):
    """Chạm giới hạn login rồi — endpoint khác vẫn chạy bình thường."""
    for i in range(5):
        client.post(
            "/auth/login",
            json={
                "email": f"spam{i}@example.com",
                "password": "wrong-password",
                "captcha": solve_captcha(client),
            },
        )
    assert client.post(
        "/auth/login",
        json={
            "email": "spam5@example.com",
            "password": "wrong-password",
            "captcha": solve_captcha(client),
        },
    ).status_code == 429
    r = client.get("/health")
    assert r.status_code == 200, r.text
    r = client.get("/auth/me")
    assert r.status_code == 401, r.text


def test_global_limit_50_per_minute(client):
    """Giới hạn chung 50/phút/IP vẫn áp cho route không miễn (/docs).

    Lưu ý: route API nằm trong router con (include_router) nên
    middleware slowapi không resolve được handler và bỏ qua giới
    hạn chung cho chúng — giới hạn riêng từng route (decorator) mới
    là lớp chặn API. /docs là route trực tiếp nên kiểm chứng được
    giới hạn chung còn hoạt động sau khi miễn static/health.
    """
    for _ in range(50):
        r = client.get("/docs")
        assert r.status_code == 200, r.text
    r = client.get("/docs")
    assert r.status_code == 429, r.text
    assert r.json()["code"] == "rate_limited"
    assert r.headers.get("Retry-After") == "60"
    assert "1 phút" in r.json()["message"]


def test_health_and_static_exempt_from_global_limit(client):
    """/health + trang/tài sản tĩnh miễn giới hạn chung: gọi quá
    50 lần/phút vẫn 200, và không ăn vào hạn mức API."""
    for _ in range(60):
        r = client.get("/health")
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "ok"
        assert r.json()["db"] in ("ok", "unavailable")
    for _ in range(60):
        r = client.get("/study")
        assert r.status_code == 200, r.text
    for _ in range(60):
        r = client.get("/__version")
        assert r.status_code == 200, r.text
    # Hạn mức API còn nguyên: /auth/me vẫn qua được (401, không 429).
    assert client.get("/auth/me").status_code == 401


def test_catalog_full_limited_after_10(client):
    """GET /catalog/full: 10 lần đầu 200, lần 11 bị chặn 429 (10/phút)."""
    w = seed_basic()
    _app().dependency_overrides[_deps().get_catalog_service] = lambda: w.catalog
    for _ in range(10):
        r = client.get("/catalog/full")
        assert r.status_code == 200, r.text
    _assert_heavy_blocked(client.get("/catalog/full"))


def test_sync_full_limited_per_user_after_10(client):
    """GET /sync/full THEO USER: user A 10 lần 200, lần 11 bị chặn 429;
    user B (khác user, CHUNG IP TestClient "testclient") vẫn 200 — chứng
    minh tách bạch theo user, không phải theo IP."""
    w = seed_basic()
    user_a = _make_user(w, "syncuser-a@example.com")
    user_b = _make_user(w, "syncuser-b@example.com")
    _app().dependency_overrides[_deps().get_sync_service] = lambda: w.sync

    async def _current_user_a():
        return user_a

    async def _current_user_b():
        return user_b

    _app().dependency_overrides[_deps().get_current_user] = _current_user_a
    headers_a = {"Authorization": f"Bearer {_token(user_a)}"}
    for _ in range(10):
        r = client.get("/sync/full", headers=headers_a)
        assert r.status_code == 200, r.text
    _assert_heavy_blocked(client.get("/sync/full", headers=headers_a))
    # User B khác, chung IP "testclient" — vẫn dùng được.
    _app().dependency_overrides[_deps().get_current_user] = _current_user_b
    r = client.get(
        "/sync/full", headers={"Authorization": f"Bearer {_token(user_b)}"}
    )
    assert r.status_code == 200, r.text


def test_catalog_full_limit_does_not_block_other_endpoints(client):
    """Chạm giới hạn /catalog/full rồi — endpoint khác vẫn chạy bình thường."""
    w = seed_basic()
    _app().dependency_overrides[_deps().get_catalog_service] = lambda: w.catalog
    for _ in range(10):
        assert client.get("/catalog/full").status_code == 200
    assert client.get("/catalog/full").status_code == 429
    r = client.get("/health")
    assert r.status_code == 200, r.text


def _request(headers=None):
    """Request giả cho unit test _sync_user_key."""
    scope = {"type": "http", "headers": headers or [], "client": ("127.0.0.1", 1234)}
    return Request(scope)


def test_sync_user_key_from_jwt():
    """JWT hợp lệ có sub → key là user:<id>."""
    user_id = uuid4()
    token = create_access_token(
        user_id=user_id,
        role="user",
        secret_key=TEST_SECRET_KEY,
        expires_at=utc(2027, 1, 1),
    )
    req = _request(headers=[(b"authorization", f"Bearer {token}".encode())])
    assert _sync_user_key(req) == f"user:{user_id}"


def test_sync_user_key_fallback_to_ip():
    """Không lấy được user ID → fallback về IP."""
    # Không có header Authorization.
    assert _sync_user_key(_request()) == "127.0.0.1"
    # Token sai dạng (không đủ 3 phần).
    req = _request(headers=[(b"authorization", b"Bearer notajwt")])
    assert _sync_user_key(req) == "127.0.0.1"
    # Payload không có sub ({} — "e30" là base64url của "{}").
    req = _request(headers=[(b"authorization", b"Bearer x.e30.y")])
    assert _sync_user_key(req) == "127.0.0.1"
