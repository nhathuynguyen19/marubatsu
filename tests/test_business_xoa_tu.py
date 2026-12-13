"""Regression business xóa mềm từ (Chủ tịch duyệt 13/12/2026).

Exact-sequence: đang có occurrence/progress/ranking/state -> Admin
xóa mềm -> occurrence loại khỏi cache/counts/delta, ranking loại,
progress/occurrence DB giữ nguyên -> khôi phục -> tính lại.
Kèm conflict written_form xóa mềm (Admin tạo/sửa, seed) và khóa
hành vi client resume/custom-link fallback trong source Study.
"""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from app.models import LearningProgress
from app.services.errors import ValidationError
from tests.test_auth import register_user
from tests.test_catalog_cache import _seed_rich
from tests.test_catalog_cache_step2 import _services_with_cache
from tests.world import run, seed_basic, utc

ROOT = Path(__file__).resolve().parent.parent


def _progress(w, user, word, mastery="known", reps=3):
    row = LearningProgress(
        id=uuid.uuid4(),
        user_id=user.id,
        word_id=word.id,
        mastery_level=mastery,
        reps=reps,
        last_marked_at=utc(2026, 12, 10),
    )
    w.store.table(LearningProgress)[row.id] = row
    return row


def test_soft_delete_excludes_occurrence_counts_delta_ranking_then_restore():
    w, _ = _seed_rich()
    cache, catalog_ram, _ = _services_with_cache(w)
    user = register_user(w, "an@example.com")
    user.username = "an.tran"
    _progress(w, user, w.w_akarui, reps=3)
    _progress(w, user, w.w_takai, reps=2)

    # Trước xóa: 4 occurrence hiện (3 của あかるい + 1 高い; bản nháp
    # trùng bài không tính công khai), ranking 2 known / 5 reps.
    assert cache.versions.occurrences.count == 4
    rows = run(w.users.ranking())
    assert (rows[0]["words"], rows[0]["times"]) == (2, 5)

    word = run(
        w.words_svc.soft_delete_word(word_id=w.w_akarui.id, is_admin=True)
    )
    run(catalog_ram.sync_cache_after_write(words=[word], revalidate=False))

    # Occurrence loại khỏi RAM/counts, DB (store) vẫn giữ nguyên.
    assert w.occ_origin.id not in cache.occurrences
    assert w.occ_l2.id not in cache.occurrences
    assert cache.versions.occurrences.count == 1
    assert run(w.occurrences.list(limit=100, only_public=True)) and all(
        o.word_id != w.w_akarui.id
        for o in run(w.occurrences.list(limit=100, only_public=True))
    )
    kept = run(
        w.occurrences.list(
            limit=100, only_public=True, include_deleted_word=True
        )
    )
    assert sum(1 for o in kept if o.word_id == w.w_akarui.id) == 3
    _stamp, count = run(w.occurrences.version_stats(only_public=True))
    assert count == 1

    # Delta: id xóa mềm + danh sách occurrence không còn từ đã xóa.
    delta = run(catalog_ram.get_catalog_delta(since=utc(2026, 12, 2)))
    assert word.id in delta.deleted_word_ids
    assert all(o.word_id != word.id for o in delta.occurrences)

    # Ranking loại progress từ đã xóa; progress DB giữ nguyên.
    rows = run(w.users.ranking())
    assert (rows[0]["words"], rows[0]["times"]) == (1, 2)
    assert len(w.store.table(LearningProgress)) == 2

    # Khôi phục: dirty occurrences -> tái kiểm tra reload, tính lại.
    word = run(
        w.words_svc.restore_word(word_id=w.w_akarui.id, is_admin=True)
    )
    run(catalog_ram.sync_cache_after_write(words=[word], revalidate=True))
    assert cache.versions.occurrences.count == 4
    assert w.occ_origin.id in cache.occurrences
    rows = run(w.users.ranking())
    assert (rows[0]["words"], rows[0]["times"]) == (2, 5)


def test_admin_create_and_update_conflict_deleted_written_form():
    w = seed_basic()
    admin = register_user(w, "admin@example.com")
    run(
        w.words_svc.soft_delete_word(word_id=w.w_akarui.id, is_admin=True)
    )
    # Admin tạo mới cùng written_form (khác reading) -> chặn, không lưu.
    result = run(
        w.words_svc.create_custom_word(
            user_id=admin.id,
            lesson_id=w.lesson_a1_l2.id,
            written_form="あかるい",
            reading="あかるい・べつ",
            meaning="bản mới",
            is_admin=True,
        )
    )
    assert result.kind == "blocked_deleted_kho"
    assert result.word.id == w.w_akarui.id
    assert result.custom_word is None

    # User thường tạo custom riêng cùng form vẫn được.
    user = register_user(w, "user@example.com")
    result = run(
        w.words_svc.create_custom_word(
            user_id=user.id,
            lesson_id=w.lesson_a1_l2.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="nghĩa riêng",
            is_admin=False,
        )
    )
    assert result.kind == "created"

    # Admin sửa từ khác thành written_form đã xóa mềm -> chặn.
    with pytest.raises(ValidationError):
        run(
            w.words_svc.update_kho_word(
                word_id=w.w_takai.id,
                written_form="あかるい",
                reading="たかい",
                meaning="cao",
                is_admin=True,
            )
        )


def test_seed_conflict_deleted_form_reported_not_recreated():
    src = (ROOT / "scripts" / "seed_vocab_temp.py").read_text(
        encoding="utf-8"
    )
    assert "words_conflict_deleted_form" in src
    assert "occurrences_conflict_deleted_form" in src
    assert "existing_by_form" in src
    # Không còn khóa trùng theo cặp (written_form, reading).
    assert "(row.written_form, row.reading): row" not in src


def test_client_resume_next_and_custom_link_fallback_source():
    study = (
        ROOT / "frontend" / "src" / "content" / "study" / "index.html"
    ).read_text(encoding="utf-8")
    # Resume: nhảy từ kế tiếp trong deck_order + ghi state mới.
    assert "jumpedNext" in study
    assert "target.deck_order[k]" in study
    # Custom link đích đã xóa: fallback nội dung riêng, giữ custom id.
    assert "fallback noi dung rieng cua dong custom" in study
    add_words = (
        ROOT / "frontend" / "src" / "content" / "add-words" / "index.html"
    ).read_text(encoding="utf-8")
    assert "blocked_deleted_kho" in add_words
