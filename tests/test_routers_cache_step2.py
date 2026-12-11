"""Test router buoc 2 ke hoach cache server — service co cache noi qua deps.

Quy tac thu tu test (bai hoc 11/12): file nay PHAI xep sau
tests/test_integration_postgres.py theo ten (test_routers_* > test_integration_*)
vi fixture dung TestClient voi app that — app.main keo app.config (settings
singleton) nen DATABASE_URL se bi dong bang theo .env neu chay truoc khi
fixture pg_uri cua test tich hop dat DATABASE_URL ve DB tam. De file nay o
test_catalog_cache_step2.py (xep truoc) lam 19 test tich hop + 1 test mailer
fail voi 'relation "users" does not exist' — da tach ra day, khong de lai.

So sanh response RAM vs DB qua HTTP tren cung World/seed.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.test_catalog_cache_step2 import _seed_user_data, _services_with_cache
from tests.test_catalog_cache import _seed_rich
from tests.test_routers import _app, _deps, _make_user, _token



@pytest.fixture
def ram_client():
    """TestClient với get_catalog_service/get_sync_service trả service
    đã nối RAM cache (preload từ World) — còn get_current_user trả
    user đã đăng ký/xác minh như fixture client của test_routers.
    Client giữ cả 2 bộ service (RAM + DB) để test đổi qua lại."""
    w, _ = _seed_rich()
    _seed_user_data(w)
    _, catalog_ram, sync_ram = _services_with_cache(w)
    user = _make_user(w, "user@example.com")
    _app().dependency_overrides[_deps().get_catalog_service] = (
        lambda: catalog_ram
    )
    _app().dependency_overrides[_deps().get_sync_service] = (
        lambda: sync_ram
    )

    async def _current_user():
        return user

    _app().dependency_overrides[_deps().get_current_user] = _current_user
    with TestClient(_app(), raise_server_exceptions=False) as c:
        c.world = w
        c.catalog_ram = catalog_ram
        c.sync_ram = sync_ram
        c.headers.update({"Authorization": f"Bearer {_token(user)}"})
        yield c
    _app().dependency_overrides.clear()


def _use_db_services(client):
    """Đổi overrides sang service đọc DB (không cache) trên cùng
    World/seed — để so sánh response RAM vs DB qua HTTP."""
    w = client.world
    _app().dependency_overrides[_deps().get_catalog_service] = (
        lambda: w.catalog
    )
    _app().dependency_overrides[_deps().get_sync_service] = lambda: w.sync


def _use_ram_services(client):
    """Đổi overrides về lại service đã nối RAM cache."""
    _app().dependency_overrides[_deps().get_catalog_service] = (
        lambda: client.catalog_ram
    )
    _app().dependency_overrides[_deps().get_sync_service] = (
        lambda: client.sync_ram
    )


def test_router_catalog_full_ram_equals_db(ram_client):
    r_ram = ram_client.get("/catalog/full")
    assert r_ram.status_code == 200, r_ram.text
    _use_db_services(ram_client)
    r_db = ram_client.get("/catalog/full")
    assert r_db.status_code == 200, r_db.text
    # /catalog/full không có `now` — JSON phải giống hệt từng byte.
    assert r_ram.json() == r_db.json()


def test_router_sync_version_and_full_ram_equals_db(ram_client):
    r_ram = ram_client.get("/sync/version")
    assert r_ram.status_code == 200, r_ram.text
    _use_db_services(ram_client)
    r_db = ram_client.get("/sync/version")
    assert r_db.status_code == 200, r_db.text
    # /sync/version có `now` (giờ gọi) — chỉ nó được phép khác.
    body_ram = r_ram.json()
    body_db = r_db.json()
    assert body_ram.pop("now") is not None
    assert body_db.pop("now") is not None
    assert body_ram == body_db

    # /sync/full: gọi lại sau khi đổi — cần đổi về RAM trước.
    _use_ram_services(ram_client)
    r_ram = ram_client.get("/sync/full")
    assert r_ram.status_code == 200, r_ram.text
    _use_db_services(ram_client)
    r_db = ram_client.get("/sync/full")
    assert r_db.status_code == 200, r_db.text
    assert r_ram.json() == r_db.json()


def test_router_delta_ram_equals_db_except_now(ram_client):
    for path in ("/catalog/delta", "/sync/delta"):
        r_ram = ram_client.get(
            path, params={"since": "2026-12-02T00:00:00Z"}
        )
        assert r_ram.status_code == 200, r_ram.text
        _use_db_services(ram_client)
        r_db = ram_client.get(
            path, params={"since": "2026-12-02T00:00:00Z"}
        )
        assert r_db.status_code == 200, r_db.text
        body_ram = r_ram.json()
        body_db = r_db.json()
        # Chỉ `now` được phép khác (mỗi lần gọi lấy giờ hiện tại).
        assert body_ram.pop("now") is not None
        assert body_db.pop("now") is not None
        assert body_ram == body_db
        # Đổi về RAM cho vòng lặp sau.
        _use_ram_services(ram_client)
