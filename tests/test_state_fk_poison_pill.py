"""State tro khoa/bai da xoa han khong duoc lam hong ca lo sync/save.

current_course_id/current_lesson_id/grammar_course_id/
grammar_lesson_id la FK sang courses/lessons. ON DELETE SET NULL chi
xu ly luc Admin xoa; may cu cache con id khoa/bai da xoa HAN roi
save_state/sync push gui id do len thi FK violation -> 500, lo sync
atomic hong ca progress di kem, client retry nguyen lo mai khong qua
(poison pill). Dich khong con dong nao trong DB thi null cot FK
(resume/filter roi ve trong/tat ca nhu khi Admin xoa), khong 500.
Khoa/bai xoa mem dong con -> FK thoa, giu id de restore resume dung.
"""
from __future__ import annotations

import uuid

from app.services.study_state import DefaultStudyStateService
from app.services.sync import ProgressPushItem, StatePushItem
from tests.world import USER1, run, seed_basic, utc

GHOST_COURSE = uuid.uuid4()
GHOST_LESSON = uuid.uuid4()


def test_sync_push_ghost_course_lesson_nulled_progress_still_saved():
    w = seed_basic()
    out = run(w.sync.push(
        user_id=USER1,
        progress=[ProgressPushItem(
            word_id=w.w_takai.id, mastery_level="known",
            last_marked_at=utc(2026, 12, 10), reps=1,
        )],
        states=[StatePushItem(
            scope_key="A2-3",
            current_course_id=GHOST_COURSE,
            current_lesson_id=GHOST_LESSON,
            grammar_course_id=GHOST_COURSE,
            grammar_lesson_id=GHOST_LESSON,
            guide_seen=True,
            updated_at=utc(2026, 12, 10),
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    # Progress trong cung lo van ghi (khong hong theo state).
    assert [r.word_id for r in out.progress] == [w.w_takai.id]
    state = out.study_states[0]
    assert state.current_course_id is None
    assert state.current_lesson_id is None
    assert state.grammar_course_id is None
    assert state.grammar_lesson_id is None
    assert state.guide_seen is True


def test_sync_push_legit_and_soft_deleted_ids_kept():
    w = seed_basic()
    w.course_a2_3.is_deleted = True
    w.lesson_a2_3_l1.is_deleted = True
    out = run(w.sync.push(
        user_id=USER1, progress=[],
        states=[StatePushItem(
            scope_key="A2-3",
            current_course_id=w.course_a2_3.id,
            current_lesson_id=w.lesson_a2_3_l1.id,
            grammar_course_id=w.course_a1_1.id,
            grammar_lesson_id=w.lesson_a1_l1.id,
            updated_at=utc(2026, 12, 10),
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    state = out.study_states[0]
    assert state.current_course_id == w.course_a2_3.id
    assert state.current_lesson_id == w.lesson_a2_3_l1.id
    assert state.grammar_course_id == w.course_a1_1.id
    assert state.grammar_lesson_id == w.lesson_a1_l1.id


def test_save_state_ghost_ids_nulled_legit_kept():
    w = seed_basic()
    svc = DefaultStudyStateService(
        w.session, study_states=w.study_states,
        courses=w.courses, lessons=w.lessons,
    )
    state = run(svc.save_state(
        USER1, "A2-3",
        current_course_id=GHOST_COURSE,
        current_lesson_id=w.lesson_a2_3_l1.id,
        grammar_course_id=w.course_a2_3.id,
        grammar_lesson_id=GHOST_LESSON,
    ))
    assert state.current_course_id is None
    assert state.current_lesson_id == w.lesson_a2_3_l1.id
    assert state.grammar_course_id == w.course_a2_3.id
    assert state.grammar_lesson_id is None
