"""Regression: tham so query chuoi/so net phai kep bien.

Sau #734 (limit/offset), cac tham so query con lai van tran:
chuoi loc/tim kiem khong max_length di thang vao truy van,
``period`` sai lang le roi nhanh lifetime, stroke am/khong lo
khong bi chan. Sau sua: ngoai bien tra 422, gia tri that cua
frontend giu nguyen.
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import catalog as catalog_router
from app.routers.deps import get_catalog_service


class _FakeCatalog:
    def __init__(self):
        self.calls = []

    async def list_foundations(self, **kw):
        self.calls.append(kw)
        return [], 0

    async def list_kanji_page(self, **kw):
        self.calls.append(kw)
        return [], 0


def _client():
    fake = _FakeCatalog()
    app = FastAPI()
    app.include_router(catalog_router.router)
    app.dependency_overrides[get_catalog_service] = lambda: fake
    return TestClient(app, raise_server_exceptions=False), fake


def test_huge_string_and_stroke_params_are_422():
    client, fake = _client()
    huge = "x" * 5000
    for url in (
        f"/catalog/foundations?q={huge}",
        f"/catalog/foundations?tag={huge}",
        f"/catalog/grammar?q={huge}",
        f"/catalog/words/by-pair?written_form={huge}&reading=a",
        "/catalog/kanji?stroke_count=-1",
        "/catalog/kanji?min_strokes=-5",
        "/catalog/kanji?max_strokes=999999",
    ):
        resp = client.get(url)
        assert resp.status_code == 422, (url[:60], resp.status_code)
    assert fake.calls == []


def test_valid_params_still_work():
    client, fake = _client()
    assert client.get(
        "/catalog/foundations?q=chao&tag=N5&level=A1"
    ).status_code == 200
    assert client.get(
        "/catalog/kanji?stroke_count=5&min_strokes=1&max_strokes=30"
    ).status_code == 200


def test_every_string_query_param_is_bounded():
    """Guard toan app: query chuoi phai co maxLength/pattern/format."""
    from app.main import app

    unbounded = []
    for path, ops in app.openapi()["paths"].items():
        for method, op in ops.items():
            for p in op.get("parameters", []):
                if p["in"] != "query":
                    continue
                schema = p.get("schema", {})
                variants = schema.get("anyOf", [schema])
                for v in variants:
                    if v.get("type") != "string":
                        continue
                    if not any(k in v for k in
                               ("maxLength", "pattern", "format", "enum")):
                        unbounded.append(f"{method} {path} {p['name']}")
    assert unbounded == [], unbounded


def test_ranking_period_pattern_and_stroke_bounds_in_openapi():
    from app.main import app

    spec = app.openapi()
    period = next(
        p for p in spec["paths"]["/ranking/data"]["get"]["parameters"]
        if p["name"] == "period")
    assert "pattern" in period["schema"], period
    for name in ("stroke_count", "min_strokes", "max_strokes"):
        p = next(
            x for x in spec["paths"]["/catalog/kanji"]["get"]["parameters"]
            if x["name"] == name)
        variant = p["schema"]["anyOf"][0]
        assert variant.get("minimum") == 0, p
        assert variant.get("maximum") == 100, p
