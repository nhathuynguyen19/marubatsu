"""Test bước 1 kế hoạch cache server — khung cache + preload (RAM).

Preload dùng fake repo (World) nên không cần Postgres thật; đường
DB thật được kiểm bằng live check (API tạm + DB tạm, xem báo cáo).
"""

from __future__ import annotations

import uuid

import pytest

from app.models import GrammarFoundation, Kanji
from app.services import catalog_cache as cache_mod
from app.services.catalog_cache import (
    CatalogCache,
    run_preload_with_retries,
)
from app.services.catalog_versions import EPOCH, compute_catalog_versions
from tests.fakes import (
    FakeGrammarFoundationRepository,
    FakeKanjiRepository,
)
from tests.world import run, seed_basic, utc


def _repos(w):
    """Fake repo cho preload — kanji/foundations lấy trực tiếp từ store."""
    return dict(
        courses=w.courses,
        lessons=w.lessons,
        words=w.words,
        occurrences=w.occurrences,
        word_characters=w.word_characters,
        characters=w.characters,
        grammar_points=w.grammar_points,
        foundations=FakeGrammarFoundationRepository(w.store),
        kanji=FakeKanjiRepository(w.store),
    )


def _seed_rich():
    """World seed_basic + thêm: ngữ pháp, ký tự + link, từ nháp,
    từ xóa mềm, occurrence nháp, 1 dòng kanji + 1 foundation."""
    w = seed_basic()
    # Ngữ pháp: 1 visible + 1 xóa mềm.
    g1 = w.grammar_point(w.lesson_a1_l1, "Điểm ngữ pháp 1")
    g1.edited_at = utc(2026, 12, 2)
    g2 = w.grammar_point(w.lesson_a1_l1, "Điểm ngữ pháp 2")
    g2.is_deleted = True
    g2.edited_at = utc(2026, 12, 3)
    # Ký tự: 明 + あ dùng bởi あかるい; 日 dùng bởi 高い; 火 không
    # dùng bởi từ nào; 骨 chỉ dùng bởi từ đã xóa mềm.
    ch_mei = w.character("明", "kanji")
    ch_a = w.character("あ", "hiragana")
    ch_nichi = w.character("日", "kanji")
    ch_hi = w.character("火", "kanji")
    ch_hone = w.character("骨", "kanji")
    w.word_character(w.w_akarui, ch_mei, 0)
    w.word_character(w.w_akarui, ch_a, 1)
    w.word_character(w.w_takai, ch_nichi, 0)
    # Từ nháp (is_public=false) + từ xóa mềm.
    draft = w.word(w.lesson_a1_l1, "ドラフト", "どらふと", "nháp")
    draft.is_public = False
    draft.edited_at = utc(2026, 12, 4)
    deleted = w.word(w.lesson_a1_l1, "削除済み", "さくじょずみ", "đã xóa")
    deleted.is_deleted = True
    deleted.edited_at = utc(2026, 12, 3)
    w.word_character(deleted, ch_hone, 0)
    # Occurrence nháp của từ công khai + đóng dấu 1 occurrence.
    occ_draft = w.occurrence(w.lesson_a1_l2, w.w_akarui)
    occ_draft.is_public = False
    w.occ_origin.edited_at = utc(2026, 12, 2)
    # 1 dòng kanji (bảng riêng) + 1 foundation.
    w.put(
        Kanji(
            id=uuid.uuid4(),
            character="日",
            on_reading="ニチ",
            kun_reading="ひ",
            meaning="ngày",
            han_viet="Nhật",
        )
    )
    w.put(
        GrammarFoundation(
            id=uuid.uuid4(),
            topic="nhóm động từ",
            content="động từ nhóm 1/2/3",
        )
    )
    return w, {
        "g1": g1,
        "g2": g2,
        "ch_mei": ch_mei,
        "ch_a": ch_a,
        "ch_nichi": ch_nichi,
        "ch_hi": ch_hi,
        "ch_hone": ch_hone,
        "draft": draft,
        "deleted": deleted,
        "occ_draft": occ_draft,
    }


def _preload(w):
    cache = CatalogCache()
    result = run(cache.preload(**_repos(w)))
    return cache, result


# -- Preload: tải đủ nhóm -------------------------------------------------


def test_preload_loads_all_groups_and_versions():
    w, extra = _seed_rich()
    cache, result = _preload(w)

    assert cache.status == "ready"
    assert cache.available is True
    assert result.counts == {
        "courses": 3,
        "lessons": 4,
        "words": 2,
        "deleted_word_ids": 1,
        "occurrences": 4,
        "written_characters": 3,
        "grammar_points": 1,
        "deleted_grammar_ids": 1,
        "foundations": 1,
        "kanji_table": 1,
    }
    # Từ nháp + từ xóa mềm không vào dict words; từ xóa mềm vào
    # deleted_word_ids để bước 2 trả delta.
    assert extra["draft"].id not in cache.words
    assert extra["deleted"].id not in cache.words
    assert cache.deleted_word_ids == {extra["deleted"].id}
    # Occurrence nháp không vào cache; by_word gom theo từ.
    assert extra["occ_draft"].id not in cache.occurrences
    assert sorted(cache.by_word[w.w_akarui.id]) == sorted(
        [w.occ_origin.id, w.occ_l2.id, w.occ_a2_3.id]
    )
    assert cache.by_word[w.w_takai.id] == [w.occ_takai_origin.id]
    # Ngữ pháp xóa mềm chỉ để lại id.
    assert extra["g1"].id in cache.grammar_points
    assert cache.deleted_grammar_ids == {extra["g2"].id}
    # Ký tự: chỉ 3 ký tự dùng bởi từ công khai visible.
    assert set(cache.written_characters) == {
        extra["ch_mei"].id,
        extra["ch_a"].id,
        extra["ch_nichi"].id,
    }
    # Version 5 nhóm cũ phải khớp đúng logic cache-delta trên cùng
    # dữ liệu. MAX tính cả dòng đã xóa mềm (từ xóa mềm edited_at
    # 12/3 → words version là 12/3) nhưng KHÔNG tính dòng nháp
    # (is_public=false lọc ra — edited_at 12/4 của từ nháp không
    # đẩy version lên); count chỉ đếm dòng visible công khai.
    expected = run(
        compute_catalog_versions(
            courses=w.courses,
            lessons=w.lessons,
            words=w.words,
            occurrences=w.occurrences,
            grammar_points=w.grammar_points,
            kanji=w.kanji,
            foundations=w.foundations,
            written_characters=w.characters,
            only_public=True,
        )
    )
    assert cache.versions == expected
    assert cache.versions.words.count == 2
    assert cache.versions.words.version == utc(2026, 12, 3)
    # Bản *Out serialize sẵn khớp model_dump.
    assert set(cache.words_json) == set(cache.words)
    from app.schemas import WordOut

    assert cache.words_json[w.w_akarui.id] == (
        WordOut.model_validate(w.w_akarui).model_dump(mode="json")
    )
    assert set(cache.courses_json) == set(cache.courses)
    assert set(cache.written_characters_json) == set(
        cache.written_characters
    )
    # View lọc: kana + kanji là subset của written_characters.
    assert {c.character for c in cache.characters_by_type("kanji")} == {
        "明",
        "日",
    }
    assert [c.character for c in cache.characters_by_type("hiragana")] == [
        "あ"
    ]


def test_preload_only_public_and_deleted_rules():
    w, extra = _seed_rich()
    cache, _ = _preload(w)
    # Từ nháp không vào cache dù có edited_at mới nhất.
    assert extra["draft"].id not in cache.words
    assert extra["draft"].id not in cache.deleted_word_ids
    # Ký tự chỉ dùng bởi từ xóa mềm / không dùng bởi từ nào đều
    # không vào cache.
    assert extra["ch_hone"].id not in cache.written_characters
    assert extra["ch_hi"].id not in cache.written_characters


def test_preload_single_source_timestamp_max_versions():
    """Bước 2: bỏ hẳn hash/EPOCH fallback (điều kiện Giám đốc Backend
    đặt) — `versions` là NGUỒN DUY NHẤT, tính bằng timestamp-max cho
    cả 8 nhóm (V11/V12 đã merge), khớp `compute_catalog_versions`
    trên cùng dữ liệu; không còn `extra_versions`."""
    w, _ = _seed_rich()
    cache1, _ = _preload(w)
    cache2, _ = _preload(w)
    assert not hasattr(cache1, "extra_versions")
    # 2 lần preload cùng dữ liệu → cùng versions (ổn định).
    assert cache1.versions == cache2.versions
    expected = run(
        compute_catalog_versions(
            courses=w.courses,
            lessons=w.lessons,
            words=w.words,
            occurrences=w.occurrences,
            grammar_points=w.grammar_points,
            kanji=w.kanji,
            foundations=w.foundations,
            written_characters=w.characters,
            only_public=True,
        )
    )
    assert cache1.versions == expected
    # Kanji + foundations: edited_at NULL → timestamp-max = EPOCH
    # (cùng đường tính như các nhóm khác, không phải fallback riêng).
    assert cache1.versions.kanji.version == EPOCH
    assert cache1.versions.kanji.count == 1
    assert cache1.versions.foundations.version == EPOCH
    assert cache1.versions.foundations.count == 1
    # Written_characters: version EPOCH (edited_at NULL). Count = 5 =
    # TẤT CẢ ký tự công khai trong bảng (明/あ/日/火/骨), không phải
    # 3 ký tự dùng trong cache — đây chính là điểm `versions` và
    # `extra_versions` bước 1 lệch nhau (hash đếm 3 theo tập dùng,
    # `compute_catalog_versions` đếm 5 theo bảng). Bước 2 chọn 1
    # nguồn duy nhất là `compute_catalog_versions`: count mô tả
    # BẢNG (để client so sánh số lượng phát hiện xóa), còn dict
    # cache chỉ giữ tập dùng (982/985 live) để phục vụ endpoint.
    assert cache1.versions.written_characters.version == EPOCH
    assert cache1.versions.written_characters.count == 5
    # Thêm 1 ký tự dùng bởi từ công khai, đóng dấu edited_at mới →
    # version nhóm written_characters NHÍCH theo timestamp-max.
    ch_new = w.character("水", "kanji")
    ch_new.edited_at = utc(2026, 12, 5)
    w.word_character(w.w_akarui, ch_new, 2)
    cache3, _ = _preload(w)
    assert (
        cache3.versions.written_characters.version == utc(2026, 12, 5)
    )
    assert cache3.versions.written_characters.count == 6
    # Ngược lại: thêm ký tự KHÔNG đóng dấu edited_at thì version
    # KHÔNG nhích (khác hash bước 1 — hash đổi theo nội dung; nay
    # version chỉ theo edited_at, đúng luật cache-delta).


def test_wait_ready_before_and_after_preload():
    w, _ = _seed_rich()
    cache = CatalogCache()
    assert run(cache.wait_ready(timeout=0.05)) is False
    run(cache.preload(**_repos(w)))
    assert run(cache.wait_ready(timeout=0.05)) is True


def test_preload_failure_keeps_previous_state():
    w, _ = _seed_rich()

    class FailingRepo:
        async def list(self, **kwargs):
            raise RuntimeError("db down")

    cache = CatalogCache()
    repos = _repos(w)
    repos["courses"] = FailingRepo()
    with pytest.raises(RuntimeError, match="db down"):
        run(cache.preload(**repos))
    # Lần tải lỗi không để lại dữ liệu nửa vời, trạng thái vẫn loading.
    assert cache.status == "loading"
    assert cache.available is False
    assert cache.words == {}
    assert cache.versions is None
    # Tải lại với repo tốt thì thành công.
    run(cache.preload(**_repos(w)))
    assert cache.status == "ready"
    assert len(cache.words) == 2


# -- Retry + fallback ------------------------------------------------------


class _FailingSessionCM:
    """Async context manager giả làm session — luôn lỗi khi mở."""

    async def __aenter__(self):
        raise RuntimeError("khong noi duoc DB")

    async def __aexit__(self, *exc):
        return False


def _failing_factory():
    return _FailingSessionCM()


def test_run_preload_retries_then_unavailable(monkeypatch):
    cache = CatalogCache()
    calls = {"n": 0}

    async def _noop_sleep(delay):
        calls["n"] += 1

    run(
        run_preload_with_retries(
            cache,
            _failing_factory,
            max_attempts=3,
            retry_delay=5.0,
            sleep=_noop_sleep,
        )
    )
    assert cache.status == "unavailable"
    assert cache.available is False
    assert calls["n"] == 2  # ngủ giữa lần 1→2 và 2→3, không ngủ sau lần 3


def test_run_preload_retries_then_succeeds(monkeypatch):
    w, _ = _seed_rich()
    cache = CatalogCache()
    attempts = {"n": 0}

    # Lần 1 lỗi, lần 2 preload thật bằng fake repo (bỏ qua session).
    async def _second_preload(c, session):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("lan dau loi")
        return await c.preload(**_repos(w))

    monkeypatch.setattr(
        cache_mod, "preload_from_session", _second_preload
    )

    class _OkSessionCM:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *exc):
            return False

    async def _noop_sleep(delay):
        return None

    run(
        run_preload_with_retries(
            cache,
            lambda: _OkSessionCM(),
            max_attempts=3,
            retry_delay=5.0,
            sleep=_noop_sleep,
        )
    )
    assert attempts["n"] == 2
    assert cache.status == "ready"
    assert cache.available is True
    assert len(cache.words) == 2
