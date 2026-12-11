"""Test bước 2 kế hoạch cache server — endpoint đọc chuyển sang RAM.

Quy tắc bắt buộc (kế hoạch §8 bước 2): response RAM vs response DB
cũ phải giống hệt (trừ `now`); dữ liệu user KHÔNG vào cache chung
(custom/progress/states vẫn đọc DB); tái kiểm tra lười §5.3C; fallback
về DB khi cache chưa sẵn/lỗi.

Dùng fake repo (World) nên không cần Postgres thật; đường DB thật
được kiểm bằng live check (API tạm + DB tạm, xem báo cáo).
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.services.catalog import DefaultCatalogService
from app.services.catalog_cache import CatalogCache
from app.services.hard_delete_tombstones import record_hard_deleted
from app.services.sync import DefaultSyncService
from tests.test_catalog_cache import _repos, _seed_rich
from tests.world import USER1, USER2, run, utc


def _services_with_cache(w):
    """(cache, catalog, sync) — cache preload từ fake repo của World."""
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
    sync = DefaultSyncService(
        w.session,
        courses=w.courses,
        lessons=w.lessons,
        words=w.words,
        occurrences=w.occurrences,
        grammar_points=w.grammar_points,
        kanji=w.kanji,
        foundations=w.foundations,
        characters=w.characters,
        custom_words=w.custom_words,
        progress=w.progress,
        study_states=w.study_states,
        word_characters=w.word_characters,
        cache=cache,
    )
    return cache, catalog, sync


def _seed_user_data(w):
    """Dữ liệu riêng từng user — để chứng minh phần user vẫn đọc DB
    (không vào cache chung) và không lẫn user."""
    w.custom_word(USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn")
    w.custom_word(USER2, w.lesson_a1_l1, "せんせい", "せんせい", "thầy")
    w.progress_row(USER1, word=w.w_akarui)
    w.progress_row(USER2, word=w.w_akarui)


# -- RAM vs DB: giống hệt ---------------------------------------------------


def test_ram_full_catalog_equals_db():
    w, _ = _seed_rich()
    _, catalog_ram, _ = _services_with_cache(w)
    assert run(catalog_ram.get_full_catalog()) == run(
        w.catalog.get_full_catalog()
    )


def test_ram_sync_full_equals_db_including_user_data():
    w, _ = _seed_rich()
    _seed_user_data(w)
    _, _, sync_ram = _services_with_cache(w)
    full_ram = run(sync_ram.get_full_catalog(user_id=USER1))
    full_db = run(w.sync.get_full_catalog(user_id=USER1))
    assert full_ram == full_db
    # Chỉ dữ liệu của USER1 (phần user đọc DB theo user, không lẫn).
    assert {c.written_form for c in full_ram.custom_words} == {
        "ともだち"
    }
    assert len(full_ram.progress) == 1
    assert full_ram.progress[0].user_id == USER1


@pytest.mark.parametrize(
    "since",
    [
        utc(1970, 1, 1),  # từ đầu — delta = gần như full
        utc(2026, 12, 2),  # có occurrence + ngữ pháp đổi
        utc(2026, 12, 3),  # từ xóa mềm + ngữ pháp xóa mềm đổi
        utc(2026, 12, 4),  # sau mọi mốc — delta rỗng (trừ versions)
    ],
)
def test_ram_delta_equals_db(since):
    w, _ = _seed_rich()
    _, catalog_ram, sync_ram = _services_with_cache(w)
    delta_ram = run(catalog_ram.get_catalog_delta(since=since))
    delta_db = run(w.catalog.get_catalog_delta(since=since))
    # `now` khác nhau vài micro giây giữa 2 lần gọi — chuẩn hóa.
    assert replace(delta_ram, now=delta_db.now) == delta_db
    # /sync/delta: phần Kho từ RAM, phần user từ DB.
    sync_ram_delta = run(
        sync_ram.get_delta(user_id=USER1, since=since)
    )
    sync_db_delta = run(w.sync.get_delta(user_id=USER1, since=since))
    assert replace(sync_ram_delta, now=sync_db_delta.now) == sync_db_delta


def test_ram_delta_hard_delete_tombstone():
    w, _ = _seed_rich()
    _, catalog_ram, _ = _services_with_cache(w)
    deleted_id = w.w_takai.id
    record_hard_deleted(deleted_id, deleted_at=utc(2026, 12, 2))
    since = utc(2026, 12, 1)
    delta_ram = run(catalog_ram.get_catalog_delta(since=since))
    delta_db = run(w.catalog.get_catalog_delta(since=since))
    assert deleted_id in delta_ram.deleted_word_ids
    assert replace(delta_ram, now=delta_db.now) == delta_db


def test_ram_versions_equals_db():
    w, _ = _seed_rich()
    _, catalog_ram, sync_ram = _services_with_cache(w)
    expected = run(w.catalog.get_versions())
    assert run(catalog_ram.get_versions()) == expected
    assert run(sync_ram.get_versions()) == expected


def test_version_only_groups_have_no_delta_rows():
    """Bước 2 quyết: kanji/foundations/written_characters chỉ có
    version, KHÔNG có delta rows — client thấy version nhóm đó khác
    thì tải lại toàn bộ nhóm từ endpoint chuyên biệt."""
    w, _ = _seed_rich()
    # Đóng dấu kanji trước preload để version nhóm kanji nhích.
    kanji_rows = run(w.kanji.list())
    assert len(kanji_rows) == 1
    kanji_rows[0].edited_at = utc(2026, 12, 5)
    _, catalog_ram, _ = _services_with_cache(w)
    since = utc(1970, 1, 1)
    delta_ram = run(catalog_ram.get_catalog_delta(since=since))
    delta_db = run(w.catalog.get_catalog_delta(since=since))
    assert delta_ram.versions.kanji.version == utc(2026, 12, 5)
    assert delta_ram.versions.kanji.count == 1
    # Delta rows RAM == DB (cả 2 đều không có dòng kanji nào) —
    # thay đổi kanji không rò rỉ thành dòng delta ở nhóm khác.
    assert replace(delta_ram, now=delta_db.now) == delta_db
    assert not hasattr(delta_ram, "kanji")


# -- Tái kiểm tra lười (§5.3C) ----------------------------------------------


def test_lazy_revalidation_within_60s_no_db_call():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    # Đổi DB sau preload: thêm từ công khai, đóng dấu mới.
    new_word = w.word(w.lesson_a1_l1, "あたらしい", "あたらしい", "mới")
    new_word.edited_at = utc(2026, 12, 6)
    # <60s từ lần tái kiểm tra gần nhất (preload vừa xong) → trả
    # snapshot RAM cũ, không thấy từ mới.
    assert run(catalog_ram.get_versions()).words.version == utc(
        2026, 12, 3
    )
    full = run(catalog_ram.get_full_catalog())
    assert new_word.id not in {row.id for row in full.words}


def test_lazy_revalidation_after_60s_reloads_drifted_group():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    new_word = w.word(w.lesson_a1_l1, "あたらしい", "あたらしい", "mới")
    new_word.edited_at = utc(2026, 12, 6)
    # Giả vờ đã >60s từ lần tái kiểm tra gần nhất.
    cache.last_revalidated_at = datetime.now(timezone.utc) - timedelta(
        seconds=61
    )
    versions = run(catalog_ram.get_versions())
    assert versions.words.version == utc(2026, 12, 6)
    assert versions.words.count == 3
    # Nhóm lệch đã reload vào RAM; nhóm khác không đổi.
    assert versions.courses.count == 3
    full = run(catalog_ram.get_full_catalog())
    assert new_word.id in {row.id for row in full.words}


def test_lazy_revalidation_db_error_keeps_snapshot():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    old_versions = run(catalog_ram.get_versions())

    async def _failing_version_stats(**kwargs):
        raise RuntimeError("db down")

    original = w.words.version_stats
    w.words.version_stats = _failing_version_stats
    try:
        cache.last_revalidated_at = datetime.now(
            timezone.utc
        ) - timedelta(seconds=61)
        # DB lỗi lúc tái kiểm tra → giữ snapshot RAM cũ, không 500.
        assert run(catalog_ram.get_versions()) == old_versions
    finally:
        w.words.version_stats = original


# -- Fallback + chờ ready ---------------------------------------------------


def test_fallback_when_cache_unavailable():
    w, _ = _seed_rich()
    _seed_user_data(w)
    cache, catalog_ram, sync_ram = _services_with_cache(w)
    cache.mark_unavailable("preload that bai (test)")
    assert run(catalog_ram.get_versions()) == run(
        w.catalog.get_versions()
    )
    assert run(catalog_ram.get_full_catalog()) == run(
        w.catalog.get_full_catalog()
    )
    assert run(sync_ram.get_full_catalog(user_id=USER1)) == run(
        w.sync.get_full_catalog(user_id=USER1)
    )
    since = utc(2026, 12, 2)
    delta_ram = run(catalog_ram.get_catalog_delta(since=since))
    delta_db = run(w.catalog.get_catalog_delta(since=since))
    assert replace(delta_ram, now=delta_db.now) == delta_db


def test_wait_ready_returns_false_immediately_when_unavailable():
    cache = CatalogCache()
    cache.mark_unavailable("preload that bai (test)")
    assert run(cache.wait_ready(timeout=30)) is False


def test_wait_ready_waits_for_slow_preload_then_serves_ram():
    """Preload đang chạy → endpoint chờ `ready` rồi phục vụ từ RAM
    (không rơi về DB chỉ vì cache chưa kịp sẵn)."""
    w, _ = _seed_rich()

    class _SlowRepo:
        """Repo bọc ngoài — list() chậm 0,3s, còn lại ủy quyền."""

        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            return getattr(self._inner, name)

        async def list(self, **kwargs):
            await asyncio.sleep(0.3)
            return await self._inner.list(**kwargs)

    repos = _repos(w)
    repos["courses"] = _SlowRepo(w.courses)
    cache = CatalogCache()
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

    async def _main():
        preload_task = asyncio.create_task(cache.preload(**repos))
        # get_versions() chờ ready (~0,3s) rồi trả versions từ RAM.
        versions = await catalog.get_versions()
        await preload_task
        return versions

    assert run(_main()) == run(w.catalog.get_versions())
    assert cache.available is True


