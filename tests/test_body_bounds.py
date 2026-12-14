"""Kẹp biên body Học/đồng bộ/từ tự tạo theo cột DB + FSRS.

Ngoài biên phải 422 ở schema (không chạm service/DB, không 500 lỗi
cột); giá trị biên hợp lệ thật vẫn qua.
"""

import math
import uuid

import pytest
from pydantic import ValidationError

from app.schemas import (
    CustomWordIn,
    GradeCustomWordIn,
    GradeWordIn,
    SaveStateIn,
    SyncPushIn,
    SyncPushProgressIn,
    SyncPushStateIn,
    UpdateKhoWordIn,
)

UID = uuid.uuid4()
NOW = "2026-12-15T00:00:00Z"


def test_custom_word_lengths_match_db_columns():
    ok = CustomWordIn(
        lesson_id=UID, written_form="あ" * 50, reading="あ" * 50,
        meaning="x" * 200,
    )
    assert len(ok.written_form) == 50
    for kwargs in (
        {"written_form": "あ" * 51, "reading": "あ"},
        {"written_form": "あ", "reading": "あ" * 51},
        {"written_form": "あ", "reading": "あ", "meaning": "x" * 201},
    ):
        with pytest.raises(ValidationError):
            CustomWordIn(lesson_id=UID, **kwargs)
    with pytest.raises(ValidationError):
        UpdateKhoWordIn(written_form="あ" * 51, reading="あ")


def test_grade_bounds_and_literal():
    ok = GradeWordIn(
        word_id=UID, grade="good", difficulty=10, stability=36500,
        client_event_id="e" * 100,
    )
    assert ok.stability == 36500
    for kwargs in (
        {"grade": "perfect", "difficulty": 5, "stability": 1},
        {"grade": "good", "difficulty": 0.5, "stability": 1},
        {"grade": "good", "difficulty": 10.5, "stability": 1},
        {"grade": "good", "difficulty": 5, "stability": 0},
        {"grade": "good", "difficulty": 5, "stability": math.inf},
        {"grade": "good", "difficulty": 5, "stability": math.nan},
        {"grade": "good", "difficulty": 5, "stability": 10**9},
    ):
        with pytest.raises(ValidationError):
            GradeWordIn(word_id=UID, **kwargs)
    with pytest.raises(ValidationError):
        GradeCustomWordIn(
            custom_word_id=UID, grade="good", difficulty=5,
            stability=-1,
        )


def test_sync_progress_bounds():
    ok = SyncPushProgressIn(
        word_id=UID, mastery_level="known", last_marked_at=NOW,
        reps=100000, difficulty=0, stability=36500, grade="hard",
        client_event_id="e" * 100,
    )
    assert ok.reps == 100000
    base = {"word_id": UID, "mastery_level": "known",
            "last_marked_at": NOW}
    for extra in (
        {"mastery_level": "mastered"},
        {"reps": -1},
        {"reps": 10**12},
        {"difficulty": 11},
        {"stability": math.nan},
        {"stability": math.inf},
        {"grade": "perfect"},
        {"client_event_id": "e" * 101},
    ):
        with pytest.raises(ValidationError):
            SyncPushProgressIn(**{**base, **extra})


def test_state_bounds():
    ok = SaveStateIn(
        selected_lesson_ids=[uuid.uuid4() for _ in range(500)],
        write_mode="guide", sound_volume=1,
    )
    assert len(ok.selected_lesson_ids) == 500
    for kwargs in (
        {"selected_lesson_ids": [uuid.uuid4() for _ in range(501)]},
        {"write_mode": "auto"},
        {"sound_volume": 1.5},
        {"sound_volume": math.nan},
    ):
        with pytest.raises(ValidationError):
            SaveStateIn(**kwargs)
    with pytest.raises(ValidationError):
        SyncPushStateIn(scope_key="s" * 101, updated_at=NOW)
    assert SyncPushStateIn(scope_key="s" * 100, updated_at=NOW)
    for extra in (
        {"selected_lesson_ids": [uuid.uuid4() for _ in range(501)]},
        {"write_mode": "auto"},
        {"sound_volume": math.inf},
    ):
        with pytest.raises(ValidationError):
            SyncPushStateIn(scope_key="study", updated_at=NOW, **extra)


def test_sync_push_still_accepts_real_shape():
    body = SyncPushIn(
        progress=[{
            "word_id": str(UID), "mastery_level": "half",
            "last_marked_at": NOW, "reps": 3, "difficulty": 5.5,
            "stability": 2.5,
        }],
        states=[{"scope_key": "study", "updated_at": NOW}],
        custom_words=[{
            "client_id": str(UID), "lesson_id": str(UID),
            "written_form": "映画", "reading": "えいが",
            "meaning": "phim",
        }],
    )
    assert body.mode == "newer_wins"
