"""Test lifespan + /health + dependency của cache server (bước 1).

TÁCH RIÊNG KHỎI tests/test_catalog_cache.py — VÀ PHẢI ĐỂ RIÊNG:
quy tắc test của repo (xem docstring tests/test_mailer_config.py)
là app.main/app.config chỉ được import lần đầu SAU khi
test_integration_postgres đặt DATABASE_URL tạm; import sớm sẽ đóng
băng DATABASE_URL thật lúc thu thập/chạy test, làm alembic upgrade
nhầm sang DB dev, DB tạm không có bảng nào → toàn bộ 17 test DB
thật lỗi "relation does not exist". File này tên
test_lifespan_* (l > i) nên pytest chạy SAU test_integration_postgres,
3 test dưới đây import app.main lười bên trong từng test.
"""

from __future__ import annotations

from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services import catalog_cache as cache_mod
from app.services.catalog_cache import CatalogCache
from tests.test_catalog_cache import _repos, _seed_rich
from tests.world import run


def test_lifespan_starts_background_preload(monkeypatch):
    """Lifespan thật (create_lifespan) chạy preload nền — cache ready
    mà app vẫn mở ngay, không chặn vì preload."""
    import time as _time

    from app.main import create_lifespan

    w, _ = _seed_rich()

    async def _stub_preload(cache, session):
        return await cache.preload(**_repos(w))

    monkeypatch.setattr(
        cache_mod, "preload_from_session", _stub_preload
    )

    class _DummySessionCM:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *exc):
            return False

    mini = FastAPI(lifespan=create_lifespan(lambda: _DummySessionCM()))
    mini.state.catalog_cache = CatalogCache()

    @mini.get("/ping")
    async def _ping():
        return {"ok": True}

    with TestClient(mini) as client:
        assert client.get("/ping").status_code == 200
        deadline = _time.monotonic() + 5.0
        while mini.state.catalog_cache.status != "ready":
            assert _time.monotonic() < deadline, "preload nen khong ready"
            _time.sleep(0.05)
        assert mini.state.catalog_cache.available is True
        assert len(mini.state.catalog_cache.words) == 2


def test_health_reports_catalog_cache_status(monkeypatch):
    """Hàm /health thật: luôn có db, chỉ thêm catalog_cache khi
    cache unavailable; DB sập vẫn status ok + db unavailable."""
    import app.main as main_mod
    from app.main import app, health

    async def _db_ok(session_factory, timeout=2.0):
        return "ok"

    async def _db_down(session_factory, timeout=2.0):
        return "unavailable"

    cache = app.state.catalog_cache
    old_status = cache.status
    try:
        monkeypatch.setattr(main_mod, "_check_db", _db_ok)
        cache.status = "unavailable"
        assert run(health()) == {
            "status": "ok",
            "db": "ok",
            "catalog_cache": "unavailable",
        }
        cache.status = "ready"
        assert run(health()) == {"status": "ok", "db": "ok"}
        cache.status = "loading"
        assert run(health()) == {"status": "ok", "db": "ok"}
        monkeypatch.setattr(main_mod, "_check_db", _db_down)
        assert run(health()) == {"status": "ok", "db": "unavailable"}
    finally:
        cache.status = old_status


def test_get_catalog_cache_dependency_returns_app_state():
    from app.main import app
    from app.routers.deps import get_catalog_cache

    request = SimpleNamespace(app=app)
    assert get_catalog_cache(request) is app.state.catalog_cache
