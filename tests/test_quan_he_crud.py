"""Regression ma trận quan hệ CRUD (Chủ tịch duyệt 13/12/2026).

Exact-sequence hard-delete từ Kho: đếm toàn bộ quan hệ -> còn
progress mà chưa xác nhận phá hủy riêng thì chặn, không xóa gì ->
xác nhận -> custom unlink giữ dòng, state/checkpoint gỡ hết kể cả
>500 dòng, kanji/occurrence/progress/characters xóa theo.
Kèm luật trùng written_form thống nhất: restore khi đã có bản hiện
cùng form bị chặn; get_by_pair không vỡ khi nhóm đa reading.
"""

from __future__ import annotations

import uuid

import pytest

from app.models import (
    CustomWord,
    LearningProgress,
    UserStudyState,
    Word,
    WordCharacter,
    WordKanji,
)
from app.services.errors import ValidationError
from tests.world import run, seed_basic

USER1 = uuid.UUID("11111111-1111-1111-1111-111111111111")
USER2 = uuid.UUID("22222222-2222-2222-2222-222222222222")


def _custom(w, user_id, word, *, deleted=False):
    row = CustomWord(
        id=uuid.uuid4(),
        user_id=user_id,
        lesson_id=w.lesson_a1_l2.id,
        written_form=word.written_form,
        reading=word.reading,
        meaning="nghĩa riêng",
        word_id=word.id,
        is_deleted=deleted,
    )
    w.store.table(CustomWord)[row.id] = row
    return row


def test_hard_delete_counts_blocks_progress_then_unlinks_all():
    w = seed_basic()
    word = w.w_takai
    custom = _custom(w, USER1, word)
    custom_deleted = _custom(w, USER2, word, deleted=True)
    w.progress_row(USER1, word=word, mastery_level="known")
    w.progress_row(USER2, word=word, mastery_level="unknown")
    # >500 state trỏ từ (bỏ trần quét 500 cũ) + 1 checkpoint trỏ từ
    # mà current trỏ từ khác.
    for i in range(505):
        w.put_study_state(
            uuid.uuid4(), f"lesson:{i}", current_word_id=word.id
        )
    w.put_study_state(
        USER1,
        "checkpoint-only",
        current_word_id=w.w_akarui.id,
        checkpoint={"id": str(word.id), "lesson": "L2"},
    )
    kanji_id = uuid.uuid4()
    w.store.table(WordKanji)[(word.id, kanji_id)] = WordKanji(
        word_id=word.id, kanji_id=kanji_id
    )
    char_id = uuid.uuid4()
    w.store.table(WordCharacter)[(word.id, char_id, 0)] = WordCharacter(
        word_id=word.id, character_id=char_id, position_in_word=0
    )

    impact = run(
        w.words_svc.preview_hard_delete_word(
            word_id=word.id, is_admin=True
        )
    )
    assert impact.custom_links == 2
    assert impact.study_states == 505
    assert impact.checkpoint_states == 1
    assert impact.word_kanji == 1
    assert impact.word_characters == 1
    assert impact.occurrences == 1
    assert impact.progress_rows == 2
    assert impact.progress_users == 2

    # Chưa xác nhận phá hủy progress: chặn rõ, không xóa/unlink gì.
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.delete_word_from_kho(
                word_id=word.id, is_admin=True
            )
        )
    assert exc.value.reason == "hard_delete_progress_confirm_required"
    assert run(w.words.get_by_id(word.id)) is not None
    assert custom.word_id == word.id
    assert len(w.store.table(LearningProgress)) == 2

    # Xác nhận riêng: xóa hẳn, custom giữ dòng đã unlink.
    run(
        w.words_svc.delete_word_from_kho(
            word_id=word.id,
            is_admin=True,
            confirm_progress_destruction=True,
        )
    )
    assert run(w.words.get_by_id(word.id, include_deleted=True)) is None
    assert custom.word_id is None
    assert custom_deleted.word_id is None
    assert custom.id in w.store.table(CustomWord)
    assert len(w.store.table(LearningProgress)) == 0
    assert len(w.store.table(WordKanji)) == 0
    assert len(w.store.table(WordCharacter)) == 0
    states = list(w.store.table(UserStudyState).values())
    assert all(st.current_word_id != word.id for st in states)
    checkpoint_only = run(
        w.study_states.get_by_user_scope(USER1, "checkpoint-only")
    )
    assert checkpoint_only.current_word_id == w.w_akarui.id
    assert checkpoint_only.checkpoint == {"lesson": "L2"}


def test_remove_origin_last_link_blocks_without_progress_confirm():
    w = seed_basic()
    w.progress_row(USER1, word=w.w_takai, mastery_level="known")
    with pytest.raises(ValidationError):
        run(
            w.words_svc.remove_origin_occurrence(
                word_id=w.w_takai.id, is_admin=True
            )
        )
    # Occurrence gốc còn nguyên vì chặn trước khi xóa dòng nào.
    assert run(w.occurrences.list_by_word(w.w_takai.id))
    result = run(
        w.words_svc.remove_origin_occurrence(
            word_id=w.w_takai.id,
            is_admin=True,
            confirm_progress_destruction=True,
        )
    )
    assert result.kind == "deleted"


def test_restore_blocked_when_visible_same_written_form():
    w = seed_basic()
    run(
        w.words_svc.soft_delete_word(
            word_id=w.w_akarui.id, is_admin=True
        )
    )
    # Bản hiện khác reading cùng written_form xuất hiện sau (dữ liệu
    # cũ/seed) -> restore phải chặn, không hai bản hiện trùng form.
    other = Word(
        id=uuid.uuid4(),
        lesson_id=w.lesson_a1_l2.id,
        written_form="あかるい",
        reading="あかるい・べつ",
        meaning="bản khác",
    )
    w.store.table(Word)[other.id] = other
    with pytest.raises(ValidationError) as exc:
        run(
            w.words_svc.restore_word(
                word_id=w.w_akarui.id, is_admin=True
            )
        )
    assert exc.value.reason == "word_restore_conflict"
    assert w.w_akarui.is_deleted


def test_get_by_pair_multi_reading_group_deterministic():
    w = seed_basic()
    other = Word(
        id=uuid.uuid4(),
        lesson_id=w.lesson_a1_l2.id,
        written_form="あかるい",
        reading="あかるい・べつ",
        meaning="bản khác",
    )
    w.store.table(Word)[other.id] = other
    # Khớp đúng reading thắng; reading lạ lấy bản đầu xác định,
    # không vỡ MultipleResultsFound như scalar_one_or_none cũ.
    assert (
        run(w.words.get_by_pair("あかるい", "あかるい・べつ")).id
        == other.id
    )
    assert run(w.words.get_by_pair("あかるい", "không-có")) is not None
    rows = run(
        w.words.list_by_written_form(
            "あかるい", include_deleted=True
        )
    )
    assert len(rows) == 2
