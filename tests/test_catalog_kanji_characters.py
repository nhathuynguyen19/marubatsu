"""Test service GET /catalog/kanji + GET /catalog/characters khong type.

(a) GET /catalog/kanji: danh sach day du cong khai de frontend tai
1 lan roi cache + loc/tim phia client (§3.4, buoc 5 ke hoach cache).
Khong tim chuoi con phia backend, khong phan trang.

(b) GET /catalog/characters: `type` thanh optional — khong truyen
thi tra tat ca cac loai; `limit` mac dinh 100 nhu truoc (khong co
tran chan), caller truyen `limit` lon de tai het trong 1 lan goi.

Test router o test_routers_kanji_characters.py (ten file sap sau
test_integration_postgres.py — xem ly do o dau file do).
"""

from __future__ import annotations

import uuid

from app.models import Kanji
from tests.world import World, run, seed_basic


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
    # Nháp (is_public=false) + xóa mềm — không được xuất hiện.
    _kanji(w, "龍", on="リュウ", meaning="rồng", is_public=False)
    _kanji(w, "山", on="サン", meaning="núi", is_deleted=True)


def _seed_chars(w: World):
    w.character("日", "kanji")
    w.character("あ", "hiragana")
    w.character("ア", "katakana")


# -- (a) GET /catalog/kanji — service ------------------------------------


def test_list_kanji_returns_all_public():
    w = seed_basic()
    _seed_kanji(w)
    rows = run(w.catalog.list_kanji())
    assert {r["character"] for r in rows} == {"水", "語"}
    by_ch = {r["character"]: r for r in rows}
    assert by_ch["水"]["on_reading"] == "スイ"
    assert by_ch["水"]["kun_reading"] == "みず"
    assert by_ch["水"]["meaning"] == "nước"
    assert by_ch["水"]["han_viet"] == "Thủy"
    # han_viet NULL thì trả null, không bịa.
    assert by_ch["語"]["han_viet"] is None


def test_list_kanji_empty():
    w = seed_basic()
    assert run(w.catalog.list_kanji()) == []


# -- (b) GET /catalog/characters — service -------------------------------


def test_list_characters_no_type_returns_all_types():
    w = seed_basic()
    _seed_chars(w)
    rows = run(w.catalog.list_characters(None))
    assert {r["character"] for r in rows} == {"日", "あ", "ア"}


def test_list_characters_with_type_still_filters():
    w = seed_basic()
    _seed_chars(w)
    rows = run(w.catalog.list_characters("hiragana"))
    assert {r["character"] for r in rows} == {"あ"}


def test_list_characters_no_type_pagination():
    w = seed_basic()
    for ch in ["あ", "い", "う", "え", "お"]:
        w.character(ch, "hiragana")
    page1 = run(w.catalog.list_characters(None, offset=0, limit=2))
    page2 = run(w.catalog.list_characters(None, offset=2, limit=2))
    page3 = run(w.catalog.list_characters(None, offset=4, limit=2))
    assert len(page1) == 2
    assert len(page2) == 2
    assert len(page3) == 1
    assert {r.character for r in page1 + page2 + page3} == {
        "あ",
        "い",
        "う",
        "え",
        "お",
    }
