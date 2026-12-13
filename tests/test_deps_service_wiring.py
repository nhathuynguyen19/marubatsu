"""Regression: factory dependency dựng service THẬT không được 500.

Lỗi live 13/12/2026 ~21:55: PR #502 gắn ``ranking=RankingRecorder``
vào ``get_catalog_service`` nhưng ``DefaultCatalogService.__init__``
không nhận ``ranking`` -> mọi endpoint ``/catalog/*`` (kanji, courses,
grammar, foundations, characters...) trả 500 ``internal_error``.
Đồng thời ``get_sync_service`` thiếu ``ranking`` nên điểm ranking lúc
sync không bao giờ được ghi (``_ranking is None``).

Test cũ đều ``dependency_overrides`` factory nên không bắt được.
Test này gọi thẳng factory thật với session/request giả (không chạm DB:
constructor chỉ giữ repository/session).
"""

from types import SimpleNamespace

from app.routers import deps
from app.services.catalog import DefaultCatalogService
from app.services.ranking import RankingRecorder
from app.services.sync import DefaultSyncService


def _request():
    return SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(catalog_cache=None))
    )


def test_get_catalog_service_constructs_real_service():
    svc = deps.get_catalog_service(request=_request(), session=object())
    assert isinstance(svc, DefaultCatalogService)


def test_catalog_endpoints_depend_on_constructible_service():
    """Trình tự thật: chọn bài -> GET .../lessons/{id}/characters 500,
    mở Kanji -> GET /catalog/kanji 500. Cả hai qua get_catalog_service
    nên factory phải dựng được (lỗi live 13/12/2026 ~21:55-21:59).
    """
    from app.routers import catalog as catalog_router

    wanted = {
        "/catalog/kanji",
        "/catalog/lessons/{lesson_id}/characters",
        "/catalog/characters",
        "/catalog/courses",
        "/catalog/grammar",
        "/catalog/foundations",
    }
    found = {}
    for route in catalog_router.router.routes:
        path = getattr(route, "path", "")
        if path in wanted and "GET" in (getattr(route, "methods", None) or set()):
            found[path] = [d.call for d in route.dependant.dependencies]
    assert set(found) == wanted
    for path, calls in found.items():
        assert deps.get_catalog_service in calls, path
    svc = deps.get_catalog_service(request=_request(), session=object())
    assert isinstance(svc, DefaultCatalogService)


def test_get_sync_service_wires_ranking_recorder():
    svc = deps.get_sync_service(request=_request(), session=object())
    assert isinstance(svc, DefaultSyncService)
    assert isinstance(svc._ranking, RankingRecorder)


def test_all_service_factories_construct(monkeypatch):
    """Mọi factory get_*_service dựng được với session giả.

    Chặn lớp lỗi kwarg lệch chữ ký constructor ở bất kỳ service nào,
    không riêng catalog/sync.
    """
    import inspect

    # Auth service đòi secret_key >= 32 ký tự từ env; cấp giá trị test.
    monkeypatch.setattr(deps.settings, "secret_key", "x" * 32, raising=False)

    checked = []
    for name in dir(deps):
        if not (name.startswith("get_") and name.endswith("_service")):
            continue
        fn = getattr(deps, name)
        if not callable(fn):
            continue
        params = inspect.signature(fn).parameters
        kwargs = {}
        if "request" in params:
            kwargs["request"] = _request()
        if "session" in params:
            kwargs["session"] = object()
        svc = fn(**kwargs)
        assert svc is not None, name
        checked.append(name)
    assert "get_catalog_service" in checked
    assert "get_sync_service" in checked
