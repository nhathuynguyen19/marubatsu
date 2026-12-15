"""Enum Hoc/dong bo o schema chua strip nhu enum feedback/role/level.

Exact-sequence: client/cache cu gui lo sync voi mastery_level
" known ", grade " good ", write_mode " guide ", mode " merge "
qua SyncPushIn roi chuyen sang service nhu router. Truoc sua schema
Literal chan 422 ca lo (retry poison pill) du gia tri canonical hop
le; sau sua validator strip truoc Literal, service ghi canonical.
Grade truc tiep va SaveStateIn cung vay. Truong tuy chon toan khoang
trang -> None; bat buoc/mode toan khoang trang, hoa thuong, khoang
trang ben trong, fullwidth/zero-width va sai that van loi.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import (
    GradeCustomWordIn,
    GradeWordIn,
    SaveStateIn,
    SyncPushIn,
)
from app.services.sync import ProgressPushItem, StatePushItem
from tests.world import USER1, run, seed_basic, utc


def test_sync_batch_padded_enums_strip_like_router():
    w = seed_basic()
    body = SyncPushIn(
        mode=" merge ",
        progress=[{
            "word_id": w.w_akarui.id,
            "mastery_level": " known ",
            "last_marked_at": utc(2026, 12, 10),
            "reps": 1,
            "grade": "\tgood\n",
            "client_event_id": "evt-enum-1",
        }],
        states=[{
            "scope_key": "study",
            "write_mode": " guide ",
            "updated_at": utc(2026, 12, 10),
        }],
    )
    assert body.mode == "merge"
    assert body.progress[0].mastery_level == "known"
    assert body.progress[0].grade == "good"
    assert body.states[0].write_mode == "guide"

    out = run(w.sync.push(
        user_id=USER1,
        mode=body.mode,
        progress=[ProgressPushItem(
            word_id=item.word_id,
            custom_word_id=item.custom_word_id,
            mastery_level=item.mastery_level,
            last_marked_at=item.last_marked_at,
            reps=item.reps,
            difficulty=item.difficulty,
            stability=item.stability,
            ever_known=item.ever_known,
            grade=item.grade,
            client_event_id=item.client_event_id,
        ) for item in body.progress],
        states=[StatePushItem(
            scope_key=item.scope_key,
            write_mode=item.write_mode,
            updated_at=item.updated_at,
        ) for item in body.states],
        custom_words=[],
        slim=True,
        pull_since=utc(2026, 12, 1),
    ))
    assert [r.mastery_level for r in out.progress] == ["known"]
    assert [s.write_mode for s in out.study_states] == ["guide"]


def test_grade_and_save_state_padded_enums_strip():
    w = seed_basic()
    assert GradeWordIn(
        word_id=w.w_akarui.id, grade=" hard　",
        difficulty=5, stability=10,
    ).grade == "hard"
    assert GradeCustomWordIn(
        custom_word_id=w.w_akarui.id, grade="\tagain\n",
        difficulty=5, stability=10,
    ).grade == "again"
    assert SaveStateIn(write_mode=" free ").write_mode == "free"


def test_blank_optional_enums_mean_none():
    assert SaveStateIn(write_mode="  \t\n ").write_mode is None
    assert SaveStateIn(write_mode=None).write_mode is None
    body = SyncPushIn(progress=[{
        "mastery_level": "half",
        "last_marked_at": utc(2026, 12, 10),
        "grade": "   ",
    }], states=[{
        "scope_key": "study",
        "write_mode": "",
        "updated_at": utc(2026, 12, 10),
    }])
    assert body.progress[0].grade is None
    assert body.states[0].write_mode is None
    assert body.mode == "newer_wins"


def test_blank_required_case_inner_and_invalid_still_rejected():
    w = seed_basic()
    for bad in ("", "   ", "GOOD", "go od", "ｇｏｏｄ", "go​od", "easy"):
        with pytest.raises(ValidationError):
            GradeWordIn(
                word_id=w.w_akarui.id, grade=bad,
                difficulty=5, stability=10,
            )
    for bad in ("", "  ", "MERGE", "newer wins", "merge​", "replace"):
        with pytest.raises(ValidationError):
            SyncPushIn(mode=bad)
    for bad in ("KNOWN", "know n", "known​", "done"):
        with pytest.raises(ValidationError):
            SyncPushIn(progress=[{
                "mastery_level": bad,
                "last_marked_at": utc(2026, 12, 10),
            }])
    assert SyncPushIn(mode="merge").mode == "merge"
