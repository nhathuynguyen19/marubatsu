"""Test per-lesson words phục vụ từ RAM cache — parity với đường DB.

Cold loader trang Học gọi ``GET /catalog/lessons/{id}/words`` 66 lần;
đọc DB mỗi lần 2,8–4,0s trên production làm tổng số từ chờ hơn 127s.
``list_words_in_lesson`` nay phục vụ từ RAM khi cache sẵn, fallback DB
khi cache chưa sẵn/lỗi. Các test này khóa parity: cùng tập từ, cùng
thứ tự (từ chính trước từ liên kết, trong từng nhóm sort theo id như
ORDER BY khóa chính của DB), cùng phân trang, cùng loại trừ
nháp/xóa mềm/chưa kích hoạt.

Dữ liệu bổ sung phải tạo TRƯỚC preload để cache chứa chúng.
"""

from __future__ import annotations

from app.services.catalog import DefaultCatalogService
from app.services.catalog_cache import CatalogCache
from tests.test_catalog_cache import _repos, _seed_rich
from tests.world import run


def _catalog_with_cache(w):
    """(cache, catalog) — cache preload từ fake repo của World."""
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
    return cache, catalog


def _ids(service, lesson, offset=0, limit=100):
    return [
        word.id
        for word in run(
            service.list_words_in_lesson(
                lesson.id, offset=offset, limit=limit
            )
        )
    ]


def test_ram_list_words_in_lesson_equals_db_all_lessons():
    w, _ = _seed_rich()
    _, catalog_ram = _catalog_with_cache(w)
    for lesson in (
        w.lesson_a1_l1,
        w.lesson_a1_l2,
        w.lesson_a2_3_l1,
        w.lesson_a2_4_l1,
    ):
        assert _ids(catalog_ram, lesson) == _ids(w.catalog, lesson)


def test_ram_list_words_excludes_draft_and_deleted():
    # lesson_a1_l1 có thêm từ nháp + từ xóa mềm trong _seed_rich.
    w, _ = _seed_rich()
    _, catalog_ram = _catalog_with_cache(w)
    assert _ids(catalog_ram, w.lesson_a1_l1) == [w.w_akarui.id]


def test_ram_list_words_primary_before_linked():
    # lesson_a1_l2: từ chính 高い trước, từ liên kết あかるい sau;
    # occurrence nháp của あかるい bị loại như DB.
    w, _ = _seed_rich()
    _, catalog_ram = _catalog_with_cache(w)
    assert _ids(catalog_ram, w.lesson_a1_l2) == [
        w.w_takai.id,
        w.w_akarui.id,
    ]


def test_ram_list_words_pagination_equals_db():
    w, _ = _seed_rich()
    _, catalog_ram = _catalog_with_cache(w)
    for offset, limit in [(0, 1), (1, 1), (0, 100), (5, 10)]:
        assert _ids(
            catalog_ram, w.lesson_a1_l2, offset=offset, limit=limit
        ) == _ids(w.catalog, w.lesson_a1_l2, offset=offset, limit=limit)


def test_ram_list_words_limit_truncation_equals_db():
    # Bài có 3 từ chính + 3 từ liên kết, limit nhỏ hơn cả hai nhóm:
    # RAM phải cắt limit từng nhóm trước merge giống hệt DB.
    w, _ = _seed_rich()
    for i in range(3):
        w.word(w.lesson_a2_4_l1, f"単語{i}", f"たんご{i}", f"từ {i}")
    for i in range(3):
        linked = w.word(w.lesson_a1_l1, f"連語{i}", f"れんご{i}", f"liên {i}")
        w.occurrence(w.lesson_a2_4_l1, linked)
    _, catalog_ram = _catalog_with_cache(w)
    for offset, limit in [(0, 2), (0, 4), (2, 2), (0, 100)]:
        assert _ids(
            catalog_ram, w.lesson_a2_4_l1, offset=offset, limit=limit
        ) == _ids(w.catalog, w.lesson_a2_4_l1, offset=offset, limit=limit)


def test_ram_list_words_excludes_inactive():
    w, _ = _seed_rich()
    inactive = w.word(w.lesson_a2_4_l1, "非活性", "ひかっせい", "chưa kích hoạt")
    inactive.is_activated = False
    # Liên kết từ chưa kích hoạt vào bài khác — cả hai đường đều loại.
    w.occurrence(w.lesson_a1_l1, inactive)
    _, catalog_ram = _catalog_with_cache(w)
    assert inactive.id not in _ids(catalog_ram, w.lesson_a1_l1)
    assert inactive.id not in _ids(catalog_ram, w.lesson_a2_4_l1)
    assert _ids(catalog_ram, w.lesson_a1_l1) == _ids(w.catalog, w.lesson_a1_l1)
    assert _ids(catalog_ram, w.lesson_a2_4_l1) == _ids(
        w.catalog, w.lesson_a2_4_l1
    )


def test_fallback_db_when_cache_unavailable():
    w, _ = _seed_rich()
    cache, catalog_ram = _catalog_with_cache(w)
    cache.mark_unavailable("preload that bai (test)")
    assert _ids(catalog_ram, w.lesson_a1_l2) == _ids(
        w.catalog, w.lesson_a1_l2
    )
