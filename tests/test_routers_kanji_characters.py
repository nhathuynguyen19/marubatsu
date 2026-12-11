"""Test router GET /catalog/kanji + GET /catalog/characters khong type.

File nay dung TestClient + import app.main (dong bang settings
singleton) nen ten file phai sap sau test_integration_postgres.py —
fixture pgserver cua file do dat DATABASE_URL truoc khi settings
duoc import lan dau; neu import app.main truoc, alembic se chay
migration len DB sai va 17 test tich hop se loi "relation does not
exist" (da gap 11/12). Test service o test_catalog_kanji_characters.py.
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.models import Kanji
from tests.world import World, seed_basic


def _kanji(
    w: World,
    ch: str,
    *,
    on: str | None = None,
    kun: str | None = None,
    meaning: str | None = None,
    han_viet: str | None = None,
    is_public: bool = True,
    is_deleted: bool = False,
) -> Kanji:
    return w.put(
        Kanji(
            id=uuid.uuid4(),
            character=ch,
            on_reading=on,
            kun_reading=kun,
            meaning=meaning,
            han_viet=han_viet,
            is_public=is_public,
            is_deleted=is_deleted,
        )
    )


def _seed_kanji(w: World):
    _kanji(
        w,
        "水",
        on="スイ",
        kun="みず",
        meaning="nước",
        han_viet="Thủy",
    )
    _kanji(
        w,
        "語",
        on="ゴ",
        kun="かたる",
        meaning="ngôn ngữ",
        han_viet=None,
    )
    # Nhap (is_public=false) + xoa mem — khong duoc xuat hien.
    _kanji(w, "龍", on="リュウ", meaning="rồng", is_public=False)
    _kanji(w, "山", on="サン", meaning="núi", is_deleted=True)


def _seed_chars(w: World):
    w.character("日", "kanji")
    w.character("あ", "hiragana")
    w.character("ア", "katakana")


def _client(w: World):
    from app.main import app
    from app.routers import deps as deps_mod

    app.dependency_overrides[deps_mod.get_catalog_service] = lambda: w.catalog
    return app


def test_kanji_via_router_public_no_token():
    w = seed_basic()
    _seed_kanji(w)
    app = _client(w)
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/catalog/kanji")
            assert r.status_code == 200, r.text
            got = {item["character"]: item for item in r.json()}
            assert set(got) == {"水", "語"}
            assert got["水"]["on_reading"] == "スイ"
            assert got["水"]["kun_reading"] == "みず"
            assert got["水"]["meaning"] == "nước"
            assert got["水"]["han_viet"] == "Thủy"
            assert got["語"]["han_viet"] is None
    finally:
        app.dependency_overrides.clear()


def test_characters_no_type_via_router():
    w = seed_basic()
    _seed_chars(w)
    app = _client(w)
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/catalog/characters")
            assert r.status_code == 200, r.text
            assert {item["character"] for item in r.json()} == {
                "日",
                "あ",
                "ア",
            }
            # Tai het 1 lan voi limit lon — du 3 loai trong 1 goi.
            r = c.get("/catalog/characters?limit=2000")
            assert r.status_code == 200, r.text
            assert len(r.json()) == 3
    finally:
        app.dependency_overrides.clear()


def test_characters_invalid_type_422():
    w = seed_basic()
    _seed_chars(w)
    app = _client(w)
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/catalog/characters?type=foo")
            assert r.status_code == 422, r.text
    finally:
        app.dependency_overrides.clear()


def test_characters_with_type_via_router_unchanged():
    w = seed_basic()
    _seed_chars(w)
    app = _client(w)
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/catalog/characters?type=kanji")
            assert r.status_code == 200, r.text
            assert [item["character"] for item in r.json()] == ["日"]
    finally:
        app.dependency_overrides.clear()
