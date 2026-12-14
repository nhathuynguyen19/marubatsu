"""Test grammar course_id V16: tạo/sửa đồng bộ, lọc/tìm theo khóa."""

from __future__ import annotations

import pytest

from app.services.errors import ValidationError
from tests.world import run, seed_basic


def _create(w, lesson, title="〜たい", usage="muốn làm"):
    return run(
        w.catalog.create_grammar_point(
            lesson_id=lesson.id,
            title=title,
            pattern="Vたい",
            usage=usage,
            examples=[],
        )
    )


def test_create_grammar_syncs_course_id():
    w = seed_basic()
    point = _create(w, w.lesson_a1_l1)
    assert point.course_id == w.course_a1_1.id
    assert point.id.startswith("g-")


def test_create_grammar_mismatched_course_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError):
        run(
            w.catalog.create_grammar_point(
                lesson_id=w.lesson_a1_l1.id,
                course_id=w.course_a2_3.id,
                title="x",
                pattern="x",
                usage="x",
                examples=[],
            )
        )


def test_update_grammar_lesson_syncs_course():
    w = seed_basic()
    point = _create(w, w.lesson_a1_l1)
    updated = run(
        w.catalog.update_grammar_point(
            point.id, lesson_id=w.lesson_a2_3_l1.id
        )
    )
    assert updated.lesson_id == w.lesson_a2_3_l1.id
    assert updated.course_id == w.course_a2_3.id


def test_list_grammar_filter_search_by_course():
    w = seed_basic()
    _create(w, w.lesson_a1_l1, title="〜たい muốn")
    _create(w, w.lesson_a2_3_l1, title="〜なければならない", usage="phải làm")
    rows = run(w.catalog.list_grammar_by_course(w.course_a1_1.id))
    assert [r.title for r in rows] == ["〜たい muốn"]
    rows = run(
        w.catalog.list_grammar_by_course(
            w.course_a2_3.id, query="なければ"
        )
    )
    assert len(rows) == 1
    rows = run(w.catalog.list_grammar_by_course(query="muốn"))
    assert len(rows) == 1


def test_grammar_tab_state_default_all_and_saved_filter():
    from app.routers.catalog import get_grammar_tab, save_grammar_tab
    from app.schemas import GrammarTabStateIn
    from tests.test_auth import register_user

    w = seed_basic()
    user = register_user(w, "gtab@example.com")
    _create(w, w.lesson_a1_l1, title="〜たい")
    _create(w, w.lesson_a2_3_l1, title="〜なければならない")
    # Chưa lưu trạng thái: mặc định tất cả.
    tab = run(get_grammar_tab(user, w.study_state, w.catalog))
    assert tab.grammar_course_id is None
    assert len(tab.grammar_points) == 2
    # Ghi trạng thái khóa/bài rồi đọc lại đúng lọc đó.
    tab = run(
        save_grammar_tab(
            GrammarTabStateIn(
                grammar_course_id=w.course_a1_1.id,
                grammar_lesson_id=w.lesson_a1_l1.id,
            ),
            user,
            w.study_state,
            w.catalog,
        )
    )
    assert [p.title for p in tab.grammar_points] == ["〜たい"]
    tab = run(get_grammar_tab(user, w.study_state, w.catalog))
    assert tab.grammar_lesson_id == w.lesson_a1_l1.id
    assert len(tab.grammar_points) == 1
