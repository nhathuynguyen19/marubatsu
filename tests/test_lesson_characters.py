"""Test endpoint gom ký tự viết của một bài — anh dặn 10/12 15:53.

GET /catalog/lessons/{lesson_id}/characters: tải HẾT written
character của bài trong 1 request (mỗi ký tự 1 lần dù dùng chung
nhiều từ), frontend lưu IndexedDB để tái sử dụng.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.world import World, run, seed_basic


def _seed_lesson_chars(w: World):
    """Bài A1-1/L1 có 2 từ dùng chung 1 ký tự: あかるい (あ, か, る, い)
    + かぜ (か, ぜ) → ký tự riêng của bài: あ, か, る, い, ぜ."""
    chars = {}
    for ch, t in [
        ("あ", "hiragana"),
        ("か", "hiragana"),
        ("る", "hiragana"),
        ("い", "hiragana"),
        ("ぜ", "hiragana"),
    ]:
        chars[ch] = w.character(ch, t)
    w.w_kaze = w.word(w.lesson_a1_l1, "かぜ", "かぜ", "gió")
    w.occ_kaze = w.occurrence(w.lesson_a1_l1, w.w_kaze)
    links = [
        (w.w_akarui, "あ", 0),
        (w.w_akarui, "か", 1),
        (w.w_akarui, "る", 2),
        (w.w_akarui, "い", 3),
        (w.w_kaze, "か", 0),
        (w.w_kaze, "ぜ", 1),
    ]
    for word, ch, pos in links:
        w.word_character(word, chars[ch], pos)
    return chars


def test_list_characters_of_lesson_dedupes():
    w = seed_basic()
    _seed_lesson_chars(w)
    rows = run(w.catalog.list_characters_of_lesson(w.lesson_a1_l1.id))
    got = sorted(r.character for r in rows)
    assert got == ["あ", "い", "か", "ぜ", "る"]
    # Mỗi ký tự kèm stroke_data.
    assert all(r.stroke_data for r in rows)


def test_list_characters_of_lesson_other_lesson_excluded():
    """Ký tự chỉ thuộc bài khác (高い ở A1-1/L2) không lọt vào L1."""
    w = seed_basic()
    chars = _seed_lesson_chars(w)
    takai_kanji = w.character("高", "kanji")
    # 'い' đã có ở L1 (từ あかるい) — link thêm vào 高い ở L2 vẫn
    # không làm '高' lọt vào L1; 'い' ở L1 là nhờ あかるい, không
    # phải nhờ 高い.
    w.word_character(w.w_takai, takai_kanji, 0)
    w.word_character(w.w_takai, chars["い"], 1)
    rows = run(w.catalog.list_characters_of_lesson(w.lesson_a1_l1.id))
    got = sorted(r.character for r in rows)
    assert "高" not in got
    assert got == ["あ", "い", "か", "ぜ", "る"]
    # Bài L2 có あかるい (link từ seed_basic) + 高い → あ, い, か, る, 高.
    rows_l2 = run(w.catalog.list_characters_of_lesson(w.lesson_a1_l2.id))
    assert sorted(r.character for r in rows_l2) == ["あ", "い", "か", "る", "高"]


def test_list_characters_of_lesson_empty():
    w = seed_basic()
    rows = run(w.catalog.list_characters_of_lesson(w.lesson_a2_4_l1.id))
    assert rows == []


def test_list_characters_of_lesson_via_router():
    """Router: GET công khai, không cần đăng nhập."""
    from app.main import app
    from app.routers import deps as deps_mod

    w = seed_basic()
    _seed_lesson_chars(w)
    app.dependency_overrides[deps_mod.get_catalog_service] = lambda: w.catalog
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get(
                f"/catalog/lessons/{w.lesson_a1_l1.id}/characters"
            )
            assert r.status_code == 200, r.text
            got = sorted(item["character"] for item in r.json())
            assert got == ["あ", "い", "か", "ぜ", "る"]
            assert all(item["stroke_data"] for item in r.json())
    finally:
        app.dependency_overrides.clear()


def test_list_characters_of_lesson_etag_304():
    """ETag: If-None-Match khớp -> 304 không payload; lệch -> 200."""
    from app.main import app
    from app.routers import deps as deps_mod

    w = seed_basic()
    _seed_lesson_chars(w)
    app.dependency_overrides[deps_mod.get_catalog_service] = lambda: w.catalog
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            url = f"/catalog/lessons/{w.lesson_a1_l1.id}/characters"
            r = c.get(url)
            assert r.status_code == 200, r.text
            etag = r.headers.get("etag")
            assert etag and "lesson-chars-" in etag
            r2 = c.get(url, headers={"If-None-Match": etag})
            assert r2.status_code == 304, r2.text
            assert r2.headers.get("etag") == etag
            assert not r2.content
            r3 = c.get(url, headers={"If-None-Match": 'W/"khac"'})
            assert r3.status_code == 200, r3.text
    finally:
        app.dependency_overrides.clear()
