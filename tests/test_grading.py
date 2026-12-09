"""Test GradingService — máy trạng thái §3.2 + từ chối §3.4."""

import pytest

from app.services.errors import (
    ForbiddenError,
    GradingRejectedError,
    NotFoundError,
    ValidationError,
)
from tests.world import USER1, USER2, run, seed_basic, utc


def test_first_grade_good():
    w = seed_basic()
    row = run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=w.w_akarui.id,
            grade="good",
            difficulty=5.28,
            stability=3.17,
            now=utc(2026, 12, 9),
        )
    )
    assert row.mastery_level == "known"
    assert row.reps == 1
    assert row.ever_known is True
    assert row.difficulty == 5.28
    assert row.stability == 3.17
    assert row.last_marked_at == utc(2026, 12, 9)
    assert w.session.commits == 1


def test_first_grade_again_and_hard():
    w = seed_basic()
    row = run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=w.w_akarui.id,
            grade="again",
            difficulty=7.19,
            stability=0.40,
        )
    )
    assert (row.mastery_level, row.reps, row.ever_known) == (
        "unknown",
        0,
        False,
    )
    row2 = run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=w.w_takai.id,
            grade="hard",
            difficulty=6.49,
            stability=1.18,
        )
    )
    assert (row2.mastery_level, row2.reps, row2.ever_known) == (
        "half",
        1,
        False,
    )


def test_unknown_then_good_becomes_known():
    w = seed_basic()
    w.progress_row(
        USER1, word=w.w_akarui, mastery_level="unknown", reps=0,
        ever_known=False,
    )
    row = run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=w.w_akarui.id,
            grade="good",
            difficulty=5.0,
            stability=3.0,
        )
    )
    assert (row.mastery_level, row.reps, row.ever_known) == (
        "known",
        1,
        True,
    )


def test_unknown_then_hard_stays_half_reps_up():
    w = seed_basic()
    w.progress_row(
        USER1, word=w.w_akarui, mastery_level="half", reps=2,
        ever_known=False,
    )
    row = run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=w.w_akarui.id,
            grade="hard",
            difficulty=6.0,
            stability=2.0,
        )
    )
    assert (row.mastery_level, row.reps, row.ever_known) == (
        "half",
        3,
        False,
    )


def test_known_then_again_becomes_forgotten_lapse():
    # L26: quên sau khi đã thuộc → forgotten, reps 0, S/D không về 0.
    w = seed_basic()
    w.progress_row(
        USER1, word=w.w_akarui, mastery_level="known", reps=5,
        difficulty=2.1, stability=11.0, ever_known=True,
    )
    row = run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=w.w_akarui.id,
            grade="again",
            difficulty=4.66,
            stability=2.44,
        )
    )
    assert (row.mastery_level, row.reps, row.ever_known) == (
        "forgotten",
        0,
        True,
    )


def test_forgotten_then_good_back_to_known():
    w = seed_basic()
    w.progress_row(
        USER1, word=w.w_akarui, mastery_level="forgotten", reps=0,
        ever_known=True,
    )
    row = run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=w.w_akarui.id,
            grade="good",
            difficulty=4.0,
            stability=2.0,
        )
    )
    assert (row.mastery_level, row.reps, row.ever_known) == (
        "known",
        1,
        True,
    )


def test_hard_rejected_for_ever_known():
    # §3.4: nút 50-50 ẩn hẳn với từ đã từng thuộc — service từ chối.
    w = seed_basic()
    w.progress_row(
        USER1, word=w.w_akarui, mastery_level="known", reps=3,
        ever_known=True,
    )
    with pytest.raises(GradingRejectedError):
        run(
            w.grading.grade_word(
                user_id=USER1,
                word_id=w.w_akarui.id,
                grade="hard",
                difficulty=6.0,
                stability=2.0,
            )
        )
    row = run(w.grading.get_progress(USER1, w.w_akarui.id))
    assert row.mastery_level == "known" and row.reps == 3
    assert w.session.rollbacks == 1


def test_hard_rejected_for_forgotten_too():
    w = seed_basic()
    w.progress_row(
        USER1, word=w.w_akarui, mastery_level="forgotten", reps=0,
        ever_known=True,
    )
    with pytest.raises(GradingRejectedError):
        run(
            w.grading.grade_word(
                user_id=USER1,
                word_id=w.w_akarui.id,
                grade="hard",
                difficulty=6.0,
                stability=2.0,
            )
        )


def test_invalid_inputs_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError):
        run(
            w.grading.grade_word(
                user_id=USER1, word_id=w.w_akarui.id, grade="easy",
                difficulty=5.0, stability=3.0,
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.grading.grade_word(
                user_id=USER1, word_id=w.w_akarui.id, grade="good",
                difficulty=10.5, stability=3.0,
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.grading.grade_word(
                user_id=USER1, word_id=w.w_akarui.id, grade="good",
                difficulty=5.0, stability=0.0,
            )
        )


def test_grade_missing_word_not_found():
    import uuid

    w = seed_basic()
    with pytest.raises(NotFoundError):
        run(
            w.grading.grade_word(
                user_id=USER1, word_id=uuid.uuid4(), grade="good",
                difficulty=5.0, stability=3.0,
            )
        )


def test_grade_custom_word_and_ownership():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè"
    )
    row = run(
        w.grading.grade_custom_word(
            user_id=USER1,
            custom_word_id=custom.id,
            grade="good",
            difficulty=5.28,
            stability=3.17,
        )
    )
    assert row.mastery_level == "known"
    assert row.custom_word_id == custom.id
    assert row.word_id is None
    with pytest.raises(ForbiddenError):
        run(
            w.grading.grade_custom_word(
                user_id=USER2,
                custom_word_id=custom.id,
                grade="good",
                difficulty=5.0,
                stability=3.0,
            )
        )


def test_get_progress_none_when_never_graded():
    w = seed_basic()
    assert run(w.grading.get_progress(USER1, w.w_akarui.id)) is None


def test_reset_progress():
    w = seed_basic()
    w.progress_row(USER1, word=w.w_akarui)
    run(w.grading.reset_progress(user_id=USER1, word_id=w.w_akarui.id))
    assert run(w.grading.get_progress(USER1, w.w_akarui.id)) is None
    # Reset lần nữa khi không có dòng cũng không lỗi.
    run(w.grading.reset_progress(user_id=USER1, word_id=w.w_akarui.id))
