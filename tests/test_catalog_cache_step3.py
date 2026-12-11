"""Test bước 3 kế hoạch cache server — write-through + tái kiểm tra
chủ động + dirty + tombstone RAM.

Quy tắc (kế hoạch §8 bước 3): ghi qua app cập nhật RAM ngay sau khi
DB commit (version nhích ngay, delta có dòng mới — không chờ 60s);
ghi ngoài app thì task nền 60s / tái kiểm tra ngay sau ghi bắt được;
write-through lỗi thì đánh dirty, lần tái kiểm tra sau reload nhóm
đó từ DB; xóa hẳn thì tombstone RAM trả id trong delta.

Dùng fake repo (World) nên không cần Postgres thật; đường DB thật
được kiểm bằng live check (API tạm + DB tạm, xem báo cáo).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.services.catalog_cache import run_revalidation_loop
from app.services.errors import ServiceError
from tests.test_catalog_cache import _repos, _seed_rich
from tests.test_catalog_cache_step2 import _services_with_cache
from tests.world import run, utc


def _revalidate_repos(w):
    """Repo cho `cache.revalidate` — giống `_repos` nhưng key ký tự
    là `written_characters` (preload dùng `characters`)."""
    repos = _repos(w)
    repos["written_characters"] = repos.pop("characters")
    return repos


class _DummySessionCM:
    """Session giả cho task nền — chỉ cần mở/đóng được; hàm
    revalidate thật được monkeypatch trong test loop."""

    async def __aenter__(self):
        return object()

    async def __aexit__(self, *exc):
        return False


# -- Write-through từ -----------------------------------------------------


def test_apply_word_update_bumps_version_immediately():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    old_version = run(catalog_ram.get_versions()).words.version
    assert old_version == utc(2026, 12, 3)
    word = run(
        w.words_svc.update_kho_word(
            word_id=w.w_akarui.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng (sửa)",
            is_admin=True,
        )
    )
    # Chỉ write-through, chưa tái kiểm tra — chứng minh apply tự
    # nhích version (không nhờ lưới 60s).
    run(catalog_ram.sync_cache_after_write(words=[word], revalidate=False))
    assert cache.words[word.id].meaning == "sáng (sửa)"
    assert cache.words_json[word.id]["meaning"] == "sáng (sửa)"
    assert cache.versions.words.version == word.edited_at
    assert cache.versions.words.version > old_version
    assert cache.versions.words.count == 2


def test_apply_word_soft_delete_and_restore_delta():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    word = run(
        w.words_svc.soft_delete_word(word_id=w.w_akarui.id, is_admin=True)
    )
    run(catalog_ram.sync_cache_after_write(words=[word], revalidate=False))
    assert word.id not in cache.words
    assert word.id not in cache.words_json
    assert cache.deleted_words[word.id].id == word.id
    assert word.id in cache.deleted_word_ids
    assert cache.versions.words.count == 1
    assert cache.versions.words.version == word.edited_at
    # Delta từ RAM (kể từ 12/2) trả id vừa xóa mềm.
    delta = run(catalog_ram.get_catalog_delta(since=utc(2026, 12, 2)))
    assert word.id in delta.deleted_word_ids
    # Khôi phục: từ về lại words, hết deleted.
    word = run(w.words_svc.restore_word(word_id=w.w_akarui.id, is_admin=True))
    run(catalog_ram.sync_cache_after_write(words=[word], revalidate=False))
    assert cache.words[word.id].id == word.id
    assert word.id not in cache.deleted_words
    assert word.id not in cache.deleted_word_ids
    assert cache.versions.words.count == 2


def test_apply_word_hard_deleted_removes_word_and_occurrences():
    w, extras = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    assert len(cache.written_characters) == 3  # 明, あ, 日
    run(
        w.words_svc.delete_word_from_kho(
            word_id=w.w_akarui.id, is_admin=True
        )
    )
    run(
        catalog_ram.sync_cache_after_write(
            hard_deleted_word_ids=[w.w_akarui.id], revalidate=False
        )
    )
    assert w.w_akarui.id not in cache.words
    assert w.w_akarui.id not in cache.words_json
    # Mọi occurrence của từ (gốc L1 + link L2 + link A2-3) đều gỡ
    # khỏi dict + index phụ.
    for occ_id in (w.occ_origin.id, w.occ_l2.id, w.occ_a2_3.id):
        assert occ_id not in cache.occurrences
        assert occ_id not in cache.occurrences_json
    assert w.w_akarui.id not in cache.by_word
    assert cache.versions.words.count == 1
    assert cache.versions.occurrences.count == 1  # chỉ còn gốc 高い
    # Tập ký tự dùng đổi (明/あ không còn ai dùng) → dirty, để tái
    # kiểm tra ngay sau ghi reload lại.
    assert "written_characters" in cache.dirty
    # Delta từ RAM trả id xóa hẳn (tombstone service đã ghi lúc xóa
    # DB, bước Q3).
    delta = run(catalog_ram.get_catalog_delta(since=utc(2026, 12, 2)))
    assert w.w_akarui.id in delta.deleted_word_ids
    # Tái kiểm tra ngay sau ghi (force) reload nhóm dirty → 明/あ
    # biến khỏi dict ký tự, chỉ còn 日 (dùng bởi 高い).
    run(catalog_ram.sync_cache_after_write(hard_deleted_word_ids=[]))
    assert "written_characters" not in cache.dirty
    assert {c.character for c in cache.written_characters.values()} == {
        "日"
    }


def test_apply_occurrence_insert_and_delete():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    old_count = cache.versions.occurrences.count
    occ = w.occurrence(w.lesson_a1_l2, w.w_takai)
    occ.edited_at = utc(2026, 12, 6)
    run(cache.apply_occurrence(occ))
    assert cache.occurrences[occ.id].id == occ.id
    assert occ.id in cache.by_word[w.w_takai.id]
    assert cache.versions.occurrences.count == old_count + 1
    assert cache.versions.occurrences.version == utc(2026, 12, 6)
    run(cache.apply_occurrence_deleted(occ.id))
    assert occ.id not in cache.occurrences
    assert occ.id not in cache.by_word.get(w.w_takai.id, [])
    assert cache.versions.occurrences.count == old_count


def test_apply_foundation_create_update_soft_delete_and_stamp():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    assert cache.versions.foundations.count == 1
    # Tạo: service PHẢI đóng dấu edited_at (sửa bước 3 — trước đây
    # service + repo đều không đóng dấu nên version không nhích).
    row = run(
        catalog_ram.create_foundation(
            topic="thể て", content="động từ thể て", is_admin=True
        )
    )
    assert row.edited_at is not None
    run(
        catalog_ram.sync_cache_after_write(
            foundations=[row], revalidate=False
        )
    )
    assert cache.foundations[row.id].topic == "thể て"
    assert cache.versions.foundations.count == 2
    assert cache.versions.foundations.version == row.edited_at
    # Sửa: đóng dấu mới, version nhích theo.
    row = run(
        catalog_ram.update_foundation(
            foundation_id=row.id, content="sửa", is_admin=True
        )
    )
    run(
        catalog_ram.sync_cache_after_write(
            foundations=[row], revalidate=False
        )
    )
    assert cache.foundations[row.id].content == "sửa"
    assert cache.versions.foundations.version == row.edited_at
    # Xóa mềm: gỡ khỏi dict, count về 1.
    row = run(
        catalog_ram.delete_foundation(foundation_id=row.id, is_admin=True)
    )
    assert row.is_deleted is True
    run(
        catalog_ram.sync_cache_after_write(
            foundations=[row], revalidate=False
        )
    )
    assert row.id not in cache.foundations
    assert cache.versions.foundations.count == 1


# -- Remove-origin (ElectionResult mang dữ liệu write-through) ------------


def test_remove_origin_elected_carries_word_and_occurrence():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    result = run(
        w.words_svc.remove_origin_occurrence(
            word_id=w.w_akarui.id, is_admin=True
        )
    )
    assert result.kind == "elected"
    assert result.word is not None
    assert result.word.lesson_id == w.lesson_a1_l2.id
    assert result.deleted_occurrence_id == w.occ_origin.id
    run(
        catalog_ram.sync_cache_after_write(
            words=[result.word],
            deleted_occurrence_ids=[result.deleted_occurrence_id],
            revalidate=False,
        )
    )
    assert cache.words[w.w_akarui.id].lesson_id == w.lesson_a1_l2.id
    assert w.occ_origin.id not in cache.occurrences
    assert w.occ_l2.id in cache.occurrences


def test_remove_origin_deleted_carries_ids():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    result = run(
        w.words_svc.remove_origin_occurrence(
            word_id=w.w_takai.id, is_admin=True
        )
    )
    assert result.kind == "deleted"
    assert result.word is None
    assert result.deleted_occurrence_id == w.occ_takai_origin.id
    run(
        catalog_ram.sync_cache_after_write(
            hard_deleted_word_ids=[result.word_id],
            deleted_occurrence_ids=[result.deleted_occurrence_id],
            revalidate=False,
        )
    )
    assert w.w_takai.id not in cache.words
    assert w.occ_takai_origin.id not in cache.occurrences
    delta = run(catalog_ram.get_catalog_delta(since=utc(2026, 12, 2)))
    assert w.w_takai.id in delta.deleted_word_ids


# -- Dirty + tái kiểm tra --------------------------------------------------


def test_dirty_group_reloads_on_next_get_versions():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    new_word = w.word(w.lesson_a1_l1, "あたらしい", "あたらしい", "mới")
    new_word.edited_at = utc(2026, 12, 6)
    # <60s nhưng dirty → lần đọc version tiếp theo reload nhóm từ
    # DB trước khi trả (đường fallback §5.4).
    cache.mark_dirty("words")
    versions = run(catalog_ram.get_versions())
    assert versions.words.version == utc(2026, 12, 6)
    assert versions.words.count == 3
    assert "words" not in cache.dirty
    full = run(catalog_ram.get_full_catalog())
    assert new_word.id in {row.id for row in full.words}


def test_revalidate_force_vs_due():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    new_word = w.word(w.lesson_a1_l1, "あたらしい", "あたらしい", "mới")
    new_word.edited_at = utc(2026, 12, 6)
    # Chưa tới 60s, không dirty, force=False → trả snapshot cũ.
    versions = run(cache.revalidate(**_revalidate_repos(w), force=False))
    assert versions.words.version == utc(2026, 12, 3)
    # force=True → kiểm tra ngay, thấy từ mới.
    versions = run(cache.revalidate(**_revalidate_repos(w), force=True))
    assert versions.words.version == utc(2026, 12, 6)
    assert versions.words.count == 3


def test_sync_cache_after_write_immediate_revalidation_catches_out_of_band():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    # Thay đổi ngoài app (seed/SQL tay) mà response không trả về —
    # tái kiểm tra ngay sau ghi (force) phải bắt được.
    new_word = w.word(w.lesson_a1_l1, "あたらしい", "あたらしい", "mới")
    new_word.edited_at = utc(2026, 12, 6)
    run(catalog_ram.sync_cache_after_write(words=[]))
    assert cache.versions.words.version == utc(2026, 12, 6)
    full = run(catalog_ram.get_full_catalog())
    assert new_word.id in {row.id for row in full.words}


def test_sync_cache_after_write_marks_dirty_on_apply_error(monkeypatch):
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    word = run(
        w.words_svc.update_kho_word(
            word_id=w.w_akarui.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng (sửa)",
            is_admin=True,
        )
    )

    async def _boom(word):
        raise RuntimeError("apply hong (test)")

    monkeypatch.setattr(cache, "apply_word", _boom)
    # Write-through lỗi → KHÔNG fail request, chỉ đánh dirty.
    run(catalog_ram.sync_cache_after_write(words=[word], revalidate=False))
    assert "words" in cache.dirty
    # Lần tái kiểm tra sau (dirty bắt buộc chạy dù <60s) reload từ
    # DB → từ sửa vẫn vào RAM + hết dirty.
    run(cache.revalidate(**_revalidate_repos(w), force=False))
    assert "words" not in cache.dirty
    assert cache.words[word.id].meaning == "sáng (sửa)"


def test_reload_cache_via_service_clears_dirty():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    new_word = w.word(w.lesson_a1_l1, "あたらしい", "あたらしい", "mới")
    new_word.edited_at = utc(2026, 12, 6)
    cache.mark_dirty("words")
    result = run(catalog_ram.reload_cache())
    assert result.counts["words"] == 3
    assert new_word.id in cache.words
    assert cache.versions.words.version == utc(2026, 12, 6)
    assert not cache.dirty


def test_cache_methods_without_cache_are_noop_or_error():
    w, _ = _seed_rich()
    # Service xây tay không truyền cache (đường DB cũ).
    assert run(w.catalog.revalidate_cache()) is None
    run(w.catalog.sync_cache_after_write(words=[]))
    with pytest.raises(ServiceError, match="chua khoi tao"):
        run(w.catalog.reload_cache())


# -- Task nền 60s ------------------------------------------------------------


def test_revalidation_loop_ticks_then_stops_on_cancel(monkeypatch):
    calls: list[bool] = []

    async def _fake_revalidate(c, session, *, force=True):
        calls.append(force)

    monkeypatch.setattr(
        "app.services.catalog_cache.revalidate_from_session",
        _fake_revalidate,
    )
    ticks = {"n": 0}

    async def _sleep(seconds):
        ticks["n"] += 1
        if ticks["n"] >= 3:
            raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        run(
            run_revalidation_loop(
                object(),  # type: ignore[arg-type] — fake revalidate không dùng cache
                lambda: _DummySessionCM(),
                interval=60.0,
                sleep=_sleep,
            )
        )
    # Ngủ trước lần kiểm tra đầu; 2 lần ngủ qua → 2 lần kiểm tra
    # force; lần ngủ thứ 3 hủy task.
    assert calls == [True, True]


def test_revalidation_loop_tolerates_db_error(monkeypatch):
    calls: list[bool] = []

    async def _flaky_revalidate(c, session, *, force=True):
        calls.append(force)
        if len(calls) == 1:
            raise RuntimeError("db down (test)")

    monkeypatch.setattr(
        "app.services.catalog_cache.revalidate_from_session",
        _flaky_revalidate,
    )
    ticks = {"n": 0}

    async def _sleep(seconds):
        ticks["n"] += 1
        if ticks["n"] >= 3:
            raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        run(
            run_revalidation_loop(
                object(),  # type: ignore[arg-type]
                lambda: _DummySessionCM(),
                interval=60.0,
                sleep=_sleep,
            )
        )
    # Lần kiểm tra đầu lỗi DB → log + thử lại chu kỳ sau, task
    # không chết; lần 2 thành công.
    assert calls == [True, True]
