"""Regression Kanji nghĩa/Hán-Việt (Chủ tịch duyệt 13/12/2026).

- Migration V31 thêm kanji.han_viet_meaning (nghĩa Hán-Việt riêng).
- Bổ sung đúng 229 âm Hán-Việt thiếu, mỗi chữ có nguồn.
- API trả han_viet_meaning; thiếu thì null.
- Modal/danh sách: On/Kun chỉ kana tách nhãn, bỏ romaji hiển thị,
  tách Nghĩa / Hán-Việt / Nghĩa Hán-Việt.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from app.models import Kanji
from app.schemas import KanjiOut
from tests.world import run, seed_basic

REPO = Path(__file__).resolve().parent.parent


def _load(name: str) -> dict:
    raw = json.loads((REPO / "scripts" / "data" / name).read_text("utf-8"))
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def test_bo_sung_du_229_am_co_nguon():
    bo_sung = _load("kanji-hanviet-bo-sung.json")
    assert len(bo_sung) == 229
    for char, entry in bo_sung.items():
        assert entry["han_viet"], char
        assert entry["source"], char
    # Mẫu đối chiếu nguồn Thiều Chửu qua phồn thể.
    assert bo_sung["数"]["han_viet"] == "Sổ"
    assert bo_sung["図"]["han_viet"] == "Đồ"
    assert bo_sung["国"]["han_viet"] == "Quốc"


def test_nghia_han_viet_rieng_co_nguon():
    meaning = _load("kanji-han-viet-meaning.json")
    assert len(meaning) >= 850
    assert "đắc" in meaning["得"]["han_viet_meaning"].lower()
    for entry in meaning.values():
        assert entry["han_viet_meaning"]
        assert entry["source"]


def test_migration_v31_noi_sau_v30():
    path = REPO / "alembic" / "versions" / "e31a2b3c4d5e_v31_kanji_han_viet_meaning.py"
    text = path.read_text("utf-8")
    assert 'revision = "e31a2b3c4d5e"' in text
    assert 'down_revision = "d30e1f2a3b4c"' in text
    assert "han_viet_meaning" in text


def test_api_tra_han_viet_meaning():
    w = seed_basic()
    w.put(Kanji(
        id=uuid.uuid4(), character="得", on_reading="トク",
        kun_reading="え · う", meaning="được", han_viet="Đắc",
        han_viet_meaning="Được; cầu mà được gọi là đắc.",
    ))
    w.put(Kanji(
        id=uuid.uuid4(), character="込", kun_reading="こむ",
        meaning="đông đúc", han_viet="Hỗn", han_viet_meaning=None,
    ))
    rows = {r["character"]: r for r in run(w.catalog.list_kanji())}
    assert rows["得"]["han_viet_meaning"].startswith("Được")
    assert rows["込"]["han_viet_meaning"] is None
    out = KanjiOut(**rows["得"])
    assert out.han_viet == "Đắc"
    assert out.han_viet_meaning.startswith("Được")


def test_frontend_on_kun_chi_kana_tach_nghia():
    html = (REPO / "frontend" / "src" / "content" / "kanji" / "index.html").read_text("utf-8")
    assert "romajiOf" not in html
    assert "'On: ' + k.onyomi" in html
    assert "'Kun: ' + k.kunyomi" in html
    assert "'Nghĩa: ' + k.meaning" in html
    assert "'Hán-Việt: ' + k.hanviet" in html
    assert "'Nghĩa Hán-Việt: ' + k.hanVietMeaning" in html
    assert "item.han_viet_meaning" in html
