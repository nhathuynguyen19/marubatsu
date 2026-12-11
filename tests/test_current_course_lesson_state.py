"""Test current_course_id/current_lesson_id trong user_study_state.

Ghi khi đổi khóa/bài qua PUT state (service save_state) và sync
push; client cũ chỉ gửi checkpoint vẫn suy được khóa/bài.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.schemas import SaveStateIn, UserStudyStateOut
from app.services.sync import StatePushItem
from tests.test_auth import register_user
from tests.world import run, seed_basic


def test_save_state_current_course_lesson():
    w = seed_basic()
    user = register_user(w, "state@example.com")
    state = run(
        w.study_state.save_state(
            user.id,
            "study",
            current_course_id=w.course_a1_1.id,
            current_lesson_id=w.lesson_a1_l2.id,
        )
    )
    assert state.current_course_id == w.course_a1_1.id
    assert state.current_lesson_id == w.lesson_a1_l2.id
    out = UserStudyStateOut.model_validate(state)
    assert out.current_lesson_id == w.lesson_a1_l2.id
    # Đổi bài: ghi đè, khóa giữ nguyên khi không truyền.
    state = run(
        w.study_state.save_state(
            user.id, "study", current_lesson_id=w.lesson_a1_l1.id
        )
    )
    assert state.current_course_id == w.course_a1_1.id
    assert state.current_lesson_id == w.lesson_a1_l1.id


def test_save_state_derives_from_checkpoint():
    w = seed_basic()
    user = register_user(w, "cp@example.com")
    state = run(
        w.study_state.save_state(
            user.id,
            "study",
            checkpoint={
                "course_id": str(w.course_a1_1.id),
                "lesson_id": str(w.lesson_a1_l1.id),
                "word_index": 3,
            },
        )
    )
    assert state.current_course_id == w.course_a1_1.id
    assert state.current_lesson_id == w.lesson_a1_l1.id


def test_sync_push_state_current_course_lesson():
    w = seed_basic()
    user = register_user(w, "push@example.com")
    item = StatePushItem(
        scope_key="study",
        checkpoint={
            "course_id": str(w.course_a1_1.id),
            "lesson_id": str(w.lesson_a1_l2.id),
        },
        updated_at=datetime.now(timezone.utc),
    )
    run(w.sync.push(user_id=user.id, progress=[], states=[item]))
    state = run(w.study_state.get_state(user.id, "study"))
    assert state.current_course_id == w.course_a1_1.id
    assert state.current_lesson_id == w.lesson_a1_l2.id


def test_save_state_in_schema_fields():
    body = SaveStateIn(
        current_course_id=uuid.uuid4(),
        current_lesson_id=uuid.uuid4(),
    )
    assert body.current_course_id is not None
    assert body.current_lesson_id is not None


def test_login_result_denormalized_course_lesson():
    from tests.test_auth import PASSWORD

    w = seed_basic()
    user = register_user(w, "denorm@example.com")
    run(
        w.study_state.save_state(
            user.id,
            "study",
            current_course_id=w.course_a1_1.id,
            current_lesson_id=w.lesson_a1_l2.id,
        )
    )
    result = run(
        w.auth.login(email="denorm@example.com", password=PASSWORD)
    )
    assert result.current_course_id == w.course_a1_1.id
    assert result.current_lesson_id == w.lesson_a1_l2.id
    refreshed = run(w.auth.refresh(refresh_token=result.refresh_token))
    assert refreshed.current_lesson_id == w.lesson_a1_l2.id
