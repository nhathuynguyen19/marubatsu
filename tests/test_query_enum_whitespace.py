"""Regression: enum query period/type phai strip nhu enum schema.

Enum body/schema da strip (#826/#830/#832/#835), nhung hai enum
query con khai pattern nguyen van o router: period=" week " va
type=" kanji " bi 422 du gia tri canonical hop le; type toan
khoang trang cung 422 thay vi coi nhu khong loc nhu level #823.
Sau sua: strip hai dau truoc pattern, type trong -> khong loc,
period trong/hoa thuong/khoang trang ben trong/fullwidth/
zero-width/sai that van 422.
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db import get_session
from app.routers import catalog as catalog_router
from app.routers import ranking as ranking_router
from app.routers.deps import (
    get_catalog_service,
    get_optional_user_id,
    get_user_repository,
)


class _FakeCatalog:
    def __init__(self):
        self.calls = []

    async def list_characters(self, character_type, **kw):
        self.calls.append(character_type)
        return []


def _catalog_client():
    fake = _FakeCatalog()
    app = FastAPI()
    app.include_router(catalog_router.router)
    app.dependency_overrides[get_catalog_service] = lambda: fake
    return TestClient(app, raise_server_exceptions=False), fake


def _ranking_client(monkeypatch):
    seen = []

    async def fake_period_ranking(session, *, period, me_id, limit):
        seen.append(period)
        return {"entries": [], "me": None}

    monkeypatch.setattr(
        ranking_router, "period_ranking", fake_period_ranking
    )
    app = FastAPI()
    app.include_router(ranking_router.router)
    app.dependency_overrides[get_optional_user_id] = lambda: None
    app.dependency_overrides[get_user_repository] = lambda: object()
    app.dependency_overrides[get_session] = lambda: object()
    return TestClient(app, raise_server_exceptions=False), seen


def test_ranking_period_whitespace_stripped(monkeypatch):
    client, seen = _ranking_client(monkeypatch)
    for raw, want in (
        (" week ", "week"),
        ("\tmonth\n", "month"),
        (" week ", "week"),
        ("　week　", "week"),
        ("week", "week"),
    ):
        resp = client.get("/ranking/data", params={"period": raw})
        assert resp.status_code == 200, (raw, resp.status_code)
        assert resp.json()["period"] == want
    assert seen == ["week", "month", "week", "week", "week"]


def test_ranking_period_invalid_still_422(monkeypatch):
    client, seen = _ranking_client(monkeypatch)
    for raw in ("", "   ", "WEEK", "Week", "we ek", "ｗｅｅｋ",
                "we​ek", "​week", "year"):
        resp = client.get("/ranking/data", params={"period": raw})
        assert resp.status_code == 422, (raw, resp.status_code)
    assert seen == []


def test_character_type_whitespace_stripped_or_no_filter():
    client, fake = _catalog_client()
    for raw, want in (
        (" kanji ", "kanji"),
        ("\thiragana\n", "hiragana"),
        ("　katakana　", "katakana"),
        ("   ", None),
        ("", None),
        ("kanji", "kanji"),
    ):
        resp = client.get(
            "/catalog/characters", params={"type": raw}
        )
        assert resp.status_code == 200, (raw, resp.status_code)
        assert fake.calls[-1] == want, (raw, fake.calls)
    resp = client.get("/catalog/characters")
    assert resp.status_code == 200
    assert fake.calls[-1] is None


def test_character_type_invalid_still_422():
    client, fake = _catalog_client()
    for raw in ("KANJI", "Kanji", "kan ji", "ｋａｎｊｉ",
                "kan​ji", "​", "romaji"):
        resp = client.get(
            "/catalog/characters", params={"type": raw}
        )
        assert resp.status_code == 422, (raw, resp.status_code)
    assert fake.calls == []
