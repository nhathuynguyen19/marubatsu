"""Test cache kết quả dựng Kanji phía server (Chủ tịch duyệt 12/12).

`GET /catalog/kanji` trước đây quét kanji + words/occurrences và
dựng lại course/lesson mỗi request (2,4–4,8s/request trên
production). Nay kết quả dựng 1 lần từ RAM cache, khóa theo version
catalog của 5 nhóm liên quan (kanji/words/occurrences/lessons/
courses) + thế hệ dữ liệu:

- Request sau trúng cache: 0 query DB, kết quả giống hệt đường DB.
- Dữ liệu liên quan đổi trong app (write-through từ/occurrence) →
  kết quả cũ hết hiệu lực ngay, kể cả khi version không nhích.
- Dữ liệu đổi ngoài app (seed/SQL tay, đóng dấu `edited_at`) → tái
  kiểm tra lười §5.3C reload nhóm lệch, kết quả mới được dựng lại.
- Nhóm không liên quan (foundations) đổi → cache vẫn trúng.
- Cache chưa sẵn/lỗi → đọc DB như cũ.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from app.models import Kanji
from app.services.catalog import DefaultCatalogService
from app.services.catalog_cache import CatalogCache
from tests.test_catalog_cache import _repos, _seed_rich
from tests.world import run, utc


def _kanji(w, ch, *, strokes=0, meaning=None, edited_at=None):
    return w.put(
        Kanji(
            id=uuid.uuid4(),
            character=ch,
            stroke_data={"p": ["M0,0"] * strokes},
            meaning=meaning,
            edited_at=edited_at or utc(2026, 12, 1),
        )
    )


def _setup():
    """World giàu + kanji 高 (trong 高い, bài L2) + 水 (chưa từ nào
    chứa), cache preload + catalog dùng cache."""
    w, _ = _seed_rich()
    _kanji(w, "高", strokes=10, meaning="cao")
    _kanji(w, "水", strokes=4, meaning="nước")
    cache = CatalogCache()
    run(cache.preload(**_repos(w)))
    catalog = DefaultCatalogService(
        w.session,
        courses=w.courses,
        lessons=w.lessons,
        words=w.words,
        occurrences=w.occurrences,
        grammar_points=w.grammar_points,
        kanji=w.kanji,
        foundations=w.foundations,
        characters=w.characters,
        word_characters=w.word_characters,
        cache=cache,
    )
    return w, cache, catalog


def _by_char(rows):
    return {row["character"]: row for row in rows}


def _count_calls(repo, *names):
    """Đếm số lần gọi các method repo (chứng minh trúng cache =
    0 query DB). Trả dict đếm, sửa tại chỗ khi gọi."""
    counts = {name: 0 for name in names}
    for name in names:
        original = getattr(repo, name)

        async def _counted(*args, _name=name, _orig=original, **kwargs):
            counts[_name] += 1
            return await _orig(*args, **kwargs)

        setattr(repo, name, _counted)
    return counts


# -- Trúng cache + giống hệt đường DB ------------------------------------


def test_kanji_rows_cached_second_request_no_db_query():
    w, _cache, catalog = _setup()
    kanji_calls = _count_calls(w.kanji, "list", "version_stats")
    word_calls = _count_calls(w.words, "list", "version_stats")

    rows1, total1 = run(catalog.list_kanji_page(limit=1000))
    rows2, total2 = run(catalog.list_kanji_page(limit=1000))

    assert total1 == total2 == 3  # 日 (seed giàu) + 高 + 水
    assert rows1 == rows2
    # Cả 2 lần đều dựng/phục vụ từ RAM: không quét DB lần nào.
    assert kanji_calls == {"list": 0, "version_stats": 0}
    assert word_calls == {"list": 0, "version_stats": 0}
    by_ch = _by_char(rows1)
    assert by_ch["高"]["lesson_name"] == "L2 Rikai"
    assert by_ch["高"]["course"] == "A1-1"
    assert by_ch["水"]["lesson_name"] is None
    assert by_ch["水"]["stroke_count_value"] == 4


def test_kanji_cache_equals_db_path_filters_and_pagination():
    w, _cache, catalog = _setup()
    for kwargs in (
        {},
        {"include_stroke_data": True},
        {"stroke_count": 4},
        {"min_strokes": 5},
        {"max_strokes": 4},
        {"limit": 2, "offset": 0},
        {"limit": 2, "offset": 2},
        {"limit": 1, "offset": 99},
    ):
        assert run(catalog.list_kanji_page(**kwargs)) == run(
            w.catalog.list_kanji_page(**kwargs)
        ), kwargs


def test_kanji_cache_not_poisoned_by_caller_mutation():
    _w, _cache, catalog = _setup()
    rows, _ = run(catalog.list_kanji_page())
    rows[0]["meaning"] = "bị sửa phía caller"
    assert rows[0]["stroke_data"] is None  # mặc định không kèm nét
    again, _ = run(
        catalog.list_kanji_page(include_stroke_data=True)
    )
    assert again[0]["meaning"] != "bị sửa phía caller"
    # Bản cache giữ stroke_data đầy đủ dù lần trước không lấy.
    assert _by_char(again)["水"]["stroke_data"] == {
        "p": ["M0,0"] * 4
    }


# -- Hết hiệu lực: ghi trong app (write-through) --------------------------


def test_word_write_through_invalidates_even_if_version_unchanged():
    w, cache, catalog = _setup()
    rows, _ = run(catalog.list_kanji_page())
    assert _by_char(rows)["水"]["lesson_name"] is None

    # Sửa written_form của 高い thành 水い trong DB + write-through
    # như router làm sau commit. edited_at giữ mốc cũ (không vượt
    # MAX version words) — version không nhích nhưng kết quả Kanji
    # vẫn phải mới nhờ thế hệ dữ liệu.
    w.w_takai.written_form = "水い"
    # Chưa write-through: vẫn trúng cache cũ (chứng minh có cache).
    rows, _ = run(catalog.list_kanji_page())
    assert _by_char(rows)["水"]["lesson_name"] is None

    run(cache.apply_word(w.w_takai))
    rows, _ = run(catalog.list_kanji_page())
    assert _by_char(rows)["水"]["lesson_name"] == "L2 Rikai"
    assert _by_char(rows)["水"]["course"] == "A1-1"


def test_occurrence_delete_write_through_invalidates():
    w, cache, catalog = _setup()
    rows, _ = run(catalog.list_kanji_page())
    assert _by_char(rows)["高"]["lesson_name"] == "L2 Rikai"

    run(cache.apply_occurrence_deleted(w.occ_takai_origin.id))
    rows, _ = run(catalog.list_kanji_page())
    # 高い không còn occurrence nào → kanji 高 mất course/lesson.
    assert _by_char(rows)["高"]["lesson_name"] is None
    assert _by_char(rows)["高"]["course"] is None


def test_unrelated_group_write_keeps_cache_hit():
    w, cache, catalog = _setup()
    rows, total = run(catalog.list_kanji_page())
    assert total == 3
    # Kanji mới chỉ có trong DB (ngoài app), chưa tới lúc tái kiểm
    # tra; ghi foundations (nhóm không liên quan) không được làm
    # mất cache Kanji.
    _kanji(w, "山", strokes=3, meaning="núi")
    foundation = next(iter(cache.foundations.values()))
    run(cache.apply_foundation(foundation))
    rows, total = run(catalog.list_kanji_page())
    assert total == 3
    assert "山" not in _by_char(rows)


# -- Hết hiệu lực: đổi ngoài app + tái kiểm tra lười -----------------------


def test_external_kanji_change_reloaded_on_revalidation():
    w, cache, catalog = _setup()
    rows, total = run(catalog.list_kanji_page())
    assert total == 3

    # Seed/SQL tay thêm kanji + đóng dấu edited_at mới hơn mốc cũ.
    _kanji(
        w,
        "山",
        strokes=3,
        meaning="núi",
        edited_at=utc(2026, 12, 6),
    )
    # Trong chu kỳ 60s: vẫn snapshot RAM (luật tái kiểm tra lười
    # chung của RAM cache).
    rows, total = run(catalog.list_kanji_page())
    assert total == 3

    # Quá 60s: request Kanji tự tái kiểm tra, reload nhóm kanji
    # lệch và dựng lại kết quả — không trả dữ liệu cũ.
    cache.last_revalidated_at = datetime.now(timezone.utc) - timedelta(
        seconds=61
    )
    rows, total = run(catalog.list_kanji_page())
    assert total == 4
    assert _by_char(rows)["山"]["meaning"] == "núi"


def test_external_word_change_reloaded_on_revalidation():
    w, cache, catalog = _setup()
    rows, _ = run(catalog.list_kanji_page())
    assert _by_char(rows)["水"]["lesson_name"] is None

    # Ngoài app: thêm từ chứa 水 ở bài L1 + occurrence, đóng dấu mới.
    new_word = w.word(w.lesson_a1_l1, "水", "みず", "nước")
    new_word.edited_at = utc(2026, 12, 6)
    occ = w.occurrence(w.lesson_a1_l1, new_word)
    occ.edited_at = utc(2026, 12, 6)
    cache.last_revalidated_at = datetime.now(timezone.utc) - timedelta(
        seconds=61
    )
    rows, _ = run(catalog.list_kanji_page())
    assert _by_char(rows)["水"]["lesson_name"] == "L1 Katsudoo"


def test_dirty_relevant_group_forces_reload_before_serving():
    w, cache, catalog = _setup()
    rows, _ = run(catalog.list_kanji_page())
    assert _by_char(rows)["水"]["lesson_name"] is None

    # Write-through lỗi → mark_dirty: request sau phải reload nhóm
    # dirty từ DB trước khi trả, không phục vụ kết quả cũ.
    new_word = w.word(w.lesson_a1_l1, "水", "みず", "nước")
    w.occurrence(w.lesson_a1_l1, new_word)
    cache.mark_dirty("words")
    cache.mark_dirty("occurrences")
    rows, _ = run(catalog.list_kanji_page())
    assert _by_char(rows)["水"]["lesson_name"] == "L1 Katsudoo"


# -- Fallback --------------------------------------------------------------


def test_fallback_to_db_when_cache_unavailable():
    w, cache, catalog = _setup()
    # Kanji chỉ có trong DB sau preload — đường DB phải thấy ngay.
    _kanji(w, "山", strokes=3, meaning="núi")
    cache.mark_unavailable("preload that bai (test)")
    rows, total = run(catalog.list_kanji_page())
    assert total == 4
    assert _by_char(rows)["山"]["meaning"] == "núi"
    assert rows == run(w.catalog.list_kanji_page())[0]
