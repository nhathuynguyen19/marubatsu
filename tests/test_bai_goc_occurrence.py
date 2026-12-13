"""Regression bài gốc theo occurrence sớm nhất (Chủ tịch duyệt 13/12).

Exact-sequence: từ ở bài sau + progress -> Admin link chung ở bài
trước -> một từ chính, hai occurrence, bài gốc chuyển về bài trước,
progress giữ nguyên, chạy lại idempotent. Kèm user link riêng không
đổi, đa reading tính riêng, xóa mềm/conflict không khôi phục,
restore tính lại, thứ tự Katsudoo/Rikai + A2-9/A2-10, cache/delta
nhận lesson_id mới qua edited_at.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from app.models import LearningProgress
from app.services.origin_lesson import course_order_key, earliest_lesson_id
from tests.test_auth import register_user
from tests.test_catalog_cache_step2 import _services_with_cache
from tests.world import run, seed_basic, utc

ROOT = Path(__file__).resolve().parent.parent


def _progress(w, user, word, reps=3):
    row = LearningProgress(
        id=uuid.uuid4(),
        user_id=user.id,
        word_id=word.id,
        mastery_level="known",
        reps=reps,
        last_marked_at=utc(2026, 12, 10),
    )
    w.store.table(LearningProgress)[row.id] = row
    return row


def test_admin_link_earlier_lesson_moves_origin_progress_kept_idempotent():
    w = seed_basic()
    admin = register_user(w, "admin@example.com")
    user = register_user(w, "user@example.com")
    # 高い gốc A1-1 L2, một occurrence; progress đã có.
    assert w.w_takai.lesson_id == w.lesson_a1_l2.id
    progress = _progress(w, user, w.w_takai, reps=3)

    result = run(
        w.words_svc.create_custom_word(
            user_id=admin.id,
            lesson_id=w.lesson_a1_l1.id,
            written_form="高い",
            reading="たかい",
            meaning="cao",
            is_admin=True,
        )
    )
    assert result.kind == "linked"
    # Một từ chính, hai occurrence, bài gốc về L1 sớm nhất.
    assert result.word.id == w.w_takai.id
    assert w.w_takai.lesson_id == w.lesson_a1_l1.id
    occs = run(w.occurrences.list_by_word(w.w_takai.id, limit=100))
    assert {o.lesson_id for o in occs} == {
        w.lesson_a1_l1.id,
        w.lesson_a1_l2.id,
    }
    # Progress theo word ID giữ nguyên.
    assert progress.word_id == w.w_takai.id
    assert progress.reps == 3
    assert len(w.store.table(LearningProgress)) == 1

    # Chạy lại cùng link: idempotent, không đổi bài gốc/edited_at,
    # không nhân đôi occurrence.
    edited_at = w.w_takai.edited_at
    again = run(
        w.words_svc.create_custom_word(
            user_id=admin.id,
            lesson_id=w.lesson_a1_l1.id,
            written_form="高い",
            reading="たかい",
            meaning="cao",
            is_admin=True,
        )
    )
    assert again.kind == "linked"
    assert w.w_takai.lesson_id == w.lesson_a1_l1.id
    assert w.w_takai.edited_at == edited_at
    assert len(run(w.occurrences.list_by_word(w.w_takai.id, limit=100))) == 2


def test_user_private_link_does_not_move_origin():
    w = seed_basic()
    user = register_user(w, "user@example.com")
    result = run(
        w.words_svc.create_custom_word(
            user_id=user.id,
            lesson_id=w.lesson_a1_l1.id,
            written_form="高い",
            reading="たかい",
            meaning="cao",
            is_admin=False,
        )
    )
    assert result.kind == "linked"
    # Link riêng không chèn occurrence -> bài gốc giữ L2.
    assert w.w_takai.lesson_id == w.lesson_a1_l2.id
    assert len(run(w.occurrences.list_by_word(w.w_takai.id, limit=100))) == 1


def test_multi_reading_each_origin_separate():
    w = seed_basic()
    admin = register_user(w, "admin@example.com")
    ichi = w.word(w.lesson_a2_3_l1, "一日", "いちにち", "một ngày")
    w.occurrence(w.lesson_a2_3_l1, ichi)
    tsui = w.word(w.lesson_a2_4_l1, "一日", "ついたち", "mùng một")
    w.occurrence(w.lesson_a2_4_l1, tsui)

    result = run(
        w.words_svc.create_custom_word(
            user_id=admin.id,
            lesson_id=w.lesson_a1_l1.id,
            written_form="一日",
            reading="いちにち",
            meaning="một ngày",
            is_admin=True,
        )
    )
    assert result.kind == "linked"
    assert result.word.id == ichi.id
    assert ichi.lesson_id == w.lesson_a1_l1.id
    # Bản reading khác không bị kéo bài gốc.
    assert tsui.lesson_id == w.lesson_a2_4_l1.id


def test_soft_delete_conflict_no_restore_origin_unchanged():
    w = seed_basic()
    admin = register_user(w, "admin@example.com")
    run(w.words_svc.soft_delete_word(word_id=w.w_takai.id, is_admin=True))
    # Xóa mềm không bầu cử/đổi bài gốc.
    assert w.w_takai.lesson_id == w.lesson_a1_l2.id

    result = run(
        w.words_svc.create_custom_word(
            user_id=admin.id,
            lesson_id=w.lesson_a1_l1.id,
            written_form="高い",
            reading="たかい・べつ",
            meaning="bản mới",
            is_admin=True,
        )
    )
    assert result.kind == "blocked_deleted_kho"
    assert w.w_takai.is_deleted
    assert w.w_takai.lesson_id == w.lesson_a1_l2.id
    occs = run(
        w.occurrences.list_by_word(
            w.w_takai.id, limit=100, include_deleted_word=True
        )
    )
    assert len(occs) == 1


def test_restore_recomputes_origin_from_earliest_occurrence():
    w = seed_basic()
    # Từ gốc A2-3 nhưng có occurrence sớm A1-1 L1 (lệch hiện hữu).
    word = w.word(w.lesson_a2_3_l1, "そと", "そと", "bên ngoài")
    w.occurrence(w.lesson_a2_3_l1, word)
    w.occurrence(w.lesson_a1_l1, word)
    run(w.words_svc.soft_delete_word(word_id=word.id, is_admin=True))
    assert word.lesson_id == w.lesson_a2_3_l1.id

    restored = run(w.words_svc.restore_word(word_id=word.id, is_admin=True))
    assert not restored.is_deleted
    assert restored.lesson_id == w.lesson_a1_l1.id


def test_order_katsudoo_before_rikai_and_course_numeric():
    katsudoo = uuid.uuid4()
    rikai = uuid.uuid4()
    assert (
        earliest_lesson_id(
            [("A1-2", 1, "Rikai", rikai), ("A1-2", 1, "Katsudoo", katsudoo)]
        )
        == katsudoo
    )
    assert course_order_key("A2-9") < course_order_key("A2-10")
    assert course_order_key("A1-2") < course_order_key("A2-1")
    assert earliest_lesson_id([]) is None


def test_cache_and_delta_see_new_origin():
    w = seed_basic()
    cache, catalog_ram, _ = _services_with_cache(w)
    admin = register_user(w, "admin@example.com")
    assert cache.words[w.w_takai.id].lesson_id == w.lesson_a1_l2.id

    result = run(
        w.words_svc.create_custom_word(
            user_id=admin.id,
            lesson_id=w.lesson_a1_l1.id,
            written_form="高い",
            reading="たかい",
            meaning="cao",
            is_admin=True,
        )
    )
    run(
        catalog_ram.sync_cache_after_write(
            words=[result.word],
            occurrences=[result.occurrence],
            revalidate=False,
        )
    )
    assert cache.words[w.w_takai.id].lesson_id == w.lesson_a1_l1.id
    assert cache.words_json[w.w_takai.id]["lesson_id"] == str(
        w.lesson_a1_l1.id
    )
    # Delta từ mốc cũ chứa từ với bài gốc mới (edited_at nhích).
    delta = run(catalog_ram.get_catalog_delta(since=utc(2026, 12, 2)))
    moved = [x for x in delta.words if x.id == w.w_takai.id]
    assert moved and moved[0].lesson_id == w.lesson_a1_l1.id


def test_seed_script_recompute_and_conflict_locked_in_source():
    seed = (ROOT / "scripts" / "seed_vocab_temp.py").read_text(
        encoding="utf-8"
    )
    assert "words_origin_recomputed" in seed
    assert "earliest_lesson_id" in seed
    assert "words_conflict_deleted_form" in seed
    # Khớp cặp đa reading trước fallback written_form.
    assert "existing_by_pair" in seed
