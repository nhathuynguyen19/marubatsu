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


def test_kanji_pagination_limit_offset_total_header():
    """Phan trang /catalog/kanji: limit/offset + X-Total-Count,
    cac trang khong trung, gop lai du tap; khong limit = toan bo."""
    w = seed_basic()
    for ch in "日月山川田中小大":
        _kanji(w, ch, on="オン", meaning="nghĩa")
    app = _client(w)
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r_all = c.get("/catalog/kanji")
            assert r_all.status_code == 200, r_all.text
            assert len(r_all.json()) == 8
            assert r_all.headers["x-total-count"] == "8"

            seen = []
            for offset in (0, 3, 6):
                r = c.get(f"/catalog/kanji?limit=3&offset={offset}")
                assert r.status_code == 200, r.text
                assert r.headers["x-total-count"] == "8"
                assert r.headers["x-offset"] == str(offset)
                assert r.headers["x-limit"] == "3"
                seen += [item["character"] for item in r.json()]
            assert len(seen) == 8
            assert len(set(seen)) == 8  # khong trung giua cac trang
            assert set(seen) == {item["character"] for item in r_all.json()}

            # Offset vuot tong -> trang rong, tong van dung.
            r = c.get("/catalog/kanji?limit=3&offset=99")
            assert r.status_code == 200 and r.json() == []
            assert r.headers["x-total-count"] == "8"
            # limit/offset sai -> 422.
            assert c.get("/catalog/kanji?limit=0").status_code == 422
            assert c.get("/catalog/kanji?offset=-1").status_code == 422
    finally:
        app.dependency_overrides.clear()
