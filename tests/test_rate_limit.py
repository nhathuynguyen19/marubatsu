"""Test chặn spam request (slowapi) cho 3 endpoint auth.

Mỗi test bắt đầu với bộ đếm sạch (conftest reset trước mỗi test).
Dùng email khác nhau cho mỗi lần gọi để không dính khóa theo email
của Đ14 (5 lần sai liên tiếp khóa 15 phút) — test này chỉ kiểm tra
lớp chặn theo IP của slowapi.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import solve_captcha
from tests.world import seed_basic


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
    for _ in range(50):
        r = client.get("/health")
        assert r.status_code == 200, r.text
    r = client.get("/health")
    assert r.status_code == 429, r.text
    assert r.json()["code"] == "rate_limited"
    assert r.headers.get("Retry-After") == "60"
    assert "1 phút" in r.json()["message"]
