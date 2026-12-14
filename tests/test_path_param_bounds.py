"""Regression: tham so duong dan chuoi phai kep bien theo cot DB.

Sau #734/#735 (limit/offset + query) va cac dot kep body,
tham so path chuoi con tran: ``scope_key`` String(100),
``code`` khoa String(10), ``character`` String(10). Chuoi
khong lo di thang vao truy van; PUT scope_key qua cot thanh
loi cot 500 thay vi 422. Sau sua: qua bien tra 422 truoc
endpoint, gia tri dung bien van qua.
"""

import uuid
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import catalog as catalog_router
from app.routers import study as study_router
from app.routers.deps import (
    get_catalog_service,
    get_current_user,
    get_study_state_service,
)

USER_ID = uuid.uuid4()


class _FakeCatalog:
    def __init__(self):
        self.calls = []

    async def get_course_by_code(self, code):
        self.calls.append(("code", code))
        return SimpleNamespace(id=uuid.uuid4(), code=code, name="Khoa")

    async def get_grammar_point(self, grammar_point_id):
        self.calls.append(("grammar", grammar_point_id))
        return SimpleNamespace(
            id=grammar_point_id, lesson_id=uuid.uuid4(), title="t",
            pattern="p", usage="u", examples=[], url=None)

    async def get_character(self, character):
        self.calls.append(("character", character))
        return SimpleNamespace(
            id=uuid.uuid4(), character=character,
            character_type="kanji", stroke_data={})


class _FakeStudy:
    def __init__(self):
        self.calls = []

    def _state(self, scope_key):
        return SimpleNamespace(user_id=USER_ID, scope_key=scope_key)

    async def get_state(self, user_id, scope_key):
        self.calls.append(("get", scope_key))
        return self._state(scope_key)

    async def save_state(self, user_id, scope_key, **kw):
        self.calls.append(("save", scope_key))
        return self._state(scope_key)

    async def reset_state(self, user_id, scope_key):
        self.calls.append(("reset", scope_key))


def _client():
    catalog, study = _FakeCatalog(), _FakeStudy()
    app = FastAPI()
    app.include_router(catalog_router.router)
    app.include_router(study_router.router)
    app.dependency_overrides[get_catalog_service] = lambda: catalog
    app.dependency_overrides[get_study_state_service] = lambda: study
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=USER_ID)
    return TestClient(app, raise_server_exceptions=False), catalog, study


def test_overlong_path_params_are_422_before_service():
    client, catalog, study = _client()
    scope = "s" * 101
    assert client.get(f"/study/states/{scope}").status_code == 422
    assert client.put(
        f"/study/states/{scope}", json={}).status_code == 422
    assert client.delete(f"/study/states/{scope}").status_code == 422
    assert client.get(
        f"/catalog/courses/by-code/{'c' * 11}").status_code == 422
    assert client.get(
        f"/catalog/characters/{'x' * 11}").status_code == 422
    assert client.get(
        f"/catalog/grammar/{'g' * 39}").status_code == 422
    assert catalog.calls == []
    assert study.calls == []


def test_exact_bound_path_params_still_work():
    client, catalog, study = _client()
    scope = "s" * 100
    assert client.get(f"/study/states/{scope}").status_code == 200
    assert client.put(
        f"/study/states/{scope}", json={}).status_code == 200
    assert client.delete(f"/study/states/{scope}").status_code == 204
    assert client.get(
        f"/catalog/courses/by-code/{'c' * 10}").status_code == 200
    assert client.get("/catalog/characters/%E6%BC%A2").status_code == 200
    assert ("character", "漢") in catalog.calls
    assert client.get(
        f"/catalog/grammar/g-{'a' * 36}").status_code == 200
    assert len(study.calls) == 3


def test_every_string_path_param_is_bounded():
    """Guard toan app: path chuoi phai co maxLength/pattern/format."""
    from app.main import app

    unbounded = []
    for path, ops in app.openapi()["paths"].items():
        for method, op in ops.items():
            for p in op.get("parameters", []):
                if p["in"] != "path" or path == "/{path}":
                    continue  # catch-all frontend, khong phai API/DB
                schema = p.get("schema", {})
                variants = schema.get("anyOf", [schema])
                for v in variants:
                    if v.get("type") != "string":
                        continue
                    if not any(k in v for k in
                               ("maxLength", "pattern", "format", "enum")):
                        unbounded.append(f"{method} {path} {p['name']}")
    assert unbounded == [], unbounded
