"""Regression: limit/offset endpoint danh sach phai kep bien.

Trinh tu loi: phan lon endpoint danh sach nhan ``offset: int = 0,
limit: int = 100`` khong kep bien. Client gui ``limit=-1`` /
``offset=-1`` thi gia tri am di thang xuong SQLAlchemy/Postgres
(LIMIT am -> loi 500), con ``limit=999999999`` dump ca bang trong
mot request. Chi admin audit + catalog/kanji da co Query(ge/le).

Sau sua: offset ge=0, limit ge=1 le=2000 (foundations admin
le=10000 vi mac dinh None = tat ca), gia tri ngoai bien tra 422.
Mac dinh hien hanh (100/1000) va loi goi frontend that
(words limit=500, lessons 100, ranking 100, characters 2000)
giu nguyen.
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import catalog as catalog_router
from app.routers.deps import get_catalog_service


class _FakeCatalog:
    def __init__(self):
        self.calls = []

    async def list_courses(self, *, offset, limit):
        self.calls.append((offset, limit))
        return []

    async def list_characters(self, type_, *, offset, limit):
        self.calls.append((offset, limit))
        return []


def _client():
    fake = _FakeCatalog()
    app = FastAPI()
    app.include_router(catalog_router.router)
    app.dependency_overrides[get_catalog_service] = lambda: fake
    return TestClient(app, raise_server_exceptions=False), fake


def test_negative_or_huge_pagination_is_422_not_500_or_dump():
    client, fake = _client()
    for url in (
        "/catalog/courses?limit=-1",
        "/catalog/courses?offset=-1",
        "/catalog/courses?limit=0",
        "/catalog/courses?limit=999999999",
        "/catalog/courses?limit=2001",
        "/catalog/characters?limit=-5",
        "/catalog/characters?offset=-5",
        # Offset khong lo vuot int8 khi bind xuong Postgres -> 500;
        # phai 422 o validation, khong cham service.
        "/catalog/courses?offset=1000000000000000000000000000000",
        "/catalog/courses?offset=1000001",
        "/catalog/characters?offset=1000001",
    ):
        resp = client.get(url)
        assert resp.status_code == 422, (url, resp.status_code, resp.text)
    # Gia tri ngoai bien khong duoc cham service/DB.
    assert fake.calls == []


def test_valid_pagination_bounds_still_work():
    client, fake = _client()
    # Mac dinh cu giu nguyen.
    assert client.get("/catalog/courses").status_code == 200
    assert fake.calls[-1] == (0, 100)
    # Loi goi frontend that: words/lessons/ranking/characters.
    assert client.get("/catalog/courses?limit=500").status_code == 200
    assert fake.calls[-1] == (0, 500)
    assert client.get("/catalog/characters?limit=2000").status_code == 200
    assert fake.calls[-1] == (0, 2000)
    assert client.get(
        "/catalog/courses?offset=10&limit=1").status_code == 200
    assert fake.calls[-1] == (10, 1)
    # Dung bien tren offset van qua (trang sau cuoi tra rong).
    assert client.get(
        "/catalog/courses?offset=1000000").status_code == 200
    assert fake.calls[-1] == (1000000, 100)


def test_every_limit_offset_query_param_is_bounded():
    """Guard toan app: khong endpoint nao de limit/offset tran."""
    from app.main import app

    unbounded = []
    for path, methods in app.openapi()["paths"].items():
        for method, operation in methods.items():
            for param in operation.get("parameters", []):
                if param.get("in") != "query":
                    continue
                if param["name"] not in ("limit", "offset"):
                    continue
                schema = param.get("schema", {})
                # limit=None (foundations/kanji): anyOf integer/null,
                # bien nam trong nhanh integer.
                branches = schema.get("anyOf", [schema])
                bounded = any(
                    "minimum" in branch and "maximum" in branch
                    for branch in branches
                )
                if not bounded:
                    unbounded.append((method, path, param["name"], schema))
    assert unbounded == []
