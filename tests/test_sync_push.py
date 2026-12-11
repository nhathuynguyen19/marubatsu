"""Test Sync push — POST /sync/push (World/fakes, khong can Postgres that).

Chi test service o day (khong import app.main): router test nam o
tests/test_routers.py (xep sau integration). Luat gop: giu ban moi
hon theo last_marked_at (tien do) / updated_at (trang thai); day
lai 2 lan khong nhan doi; muc tro toi tu khong ton tai thi bo qua.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.services.errors import ValidationError
from app.services.sync import ProgressPushItem, StatePushItem
from tests.world import USER1, USER2, run, seed_basic, utc


def _prog(*, word=None, custom_word=None, mastery="known", marked=None, **kw):
    return ProgressPushItem(
        word_id=word.id if word else None,
        custom_word_id=custom_word.id if custom_word else None,
        mastery_level=mastery,
        last_marked_at=marked or utc(2026, 12, 5),
        **kw,
    )


def _state(scope="A1-1", *, updated=None, **kw):
    return StatePushItem(
        scope_key=scope, updated_at=updated or utc(2026, 12, 5), **kw
    )


def test_push_new_progress():
    w = seed_basic()
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[_prog(word=w.w_akarui)],
            states=[],
        )
    )
    assert len(out.progress) == 1
    row = out.progress[0]
    assert row.word_id == w.w_akarui.id
    assert row.mastery_level == "known"
    assert row.user_id == USER1
    # Du lieu Kho van day du trong response (cung dang GET /sync/full).
    assert len(out.words) > 0 and len(out.courses) > 0


def test_push_older_keeps_server():
    w = seed_basic()
    w.progress_row(
        USER1,
        word=w.w_akarui,
        mastery_level="known",
        last_marked_at=utc(2026, 12, 5),
    )
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                _prog(
                    word=w.w_akarui,
                    mastery="forgotten",
                    marked=utc(2026, 12, 1),
                )
            ],
            states=[],
        )
    )
    assert len(out.progress) == 1
    assert out.progress[0].mastery_level == "known"
    assert out.progress[0].last_marked_at == utc(2026, 12, 5)


def test_push_newer_overwrites():
    w = seed_basic()
    w.progress_row(
        USER1,
        word=w.w_akarui,
        mastery_level="forgotten",
        last_marked_at=utc(2026, 12, 1),
        reps=0,
        ever_known=False,
    )
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                _prog(
                    word=w.w_akarui,
                    mastery="known",
                    marked=utc(2026, 12, 5),
                    reps=3,
                    ever_known=True,
                )
            ],
            states=[],
        )
    )
    assert len(out.progress) == 1
    row = out.progress[0]
    assert row.mastery_level == "known"
    assert row.reps == 3
    assert row.ever_known is True
    assert row.last_marked_at == utc(2026, 12, 5)


def test_push_same_twice_no_duplicates():
    w = seed_basic()
    item = _prog(word=w.w_akarui)
    run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    assert len(out.progress) == 1


def test_push_skips_missing_word_and_foreign_custom_word():
    w = seed_basic()
    other_custom = w.custom_word(
        USER2, w.lesson_a1_l1, "よる", "yoru", "đêm"
    )
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                ProgressPushItem(
                    word_id=uuid4(),
                    mastery_level="known",
                    last_marked_at=utc(2026, 12, 5),
                ),
                _prog(custom_word=other_custom),
            ],
            states=[],
        )
    )
    assert out.progress == []


def test_push_custom_word_own():
    w = seed_basic()
    mine = w.custom_word(
        USER1, w.lesson_a1_l1, "あさ", "asa", "buổi sáng"
    )
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[_prog(custom_word=mine)],
            states=[],
        )
    )
    assert len(out.progress) == 1
    assert out.progress[0].custom_word_id == mine.id


def test_push_states_newer_older():
    w = seed_basic()
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[],
            states=[
                _state(
                    "A1-1",
                    updated=utc(2026, 12, 5),
                    current_word_id=w.w_akarui.id,
                    write_mode="guide",
                )
            ],
        )
    )
    assert len(out.study_states) == 1
    assert out.study_states[0].current_word_id == w.w_akarui.id
    assert out.study_states[0].write_mode == "guide"
    # Day ban cu hon -> server giu ban moi hon.
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[],
            states=[
                _state(
                    "A1-1",
                    updated=utc(2026, 12, 1),
                    current_word_id=w.w_takai.id,
                    write_mode="free",
                )
            ],
        )
    )
    assert out.study_states[0].current_word_id == w.w_akarui.id
    assert out.study_states[0].write_mode == "guide"
    # Day ban moi hon -> ghi de, updated_at doi theo moc client.
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[],
            states=[
                _state(
                    "A1-1",
                    updated=utc(2026, 12, 6),
                    current_word_id=w.w_takai.id,
                    write_mode="free",
                )
            ],
        )
    )
    assert len(out.study_states) == 1
    assert out.study_states[0].current_word_id == w.w_takai.id
    assert out.study_states[0].write_mode == "free"
    assert out.study_states[0].updated_at == utc(2026, 12, 6)


def test_push_state_sidebar_none_not_null():
    # V19 sidebar_is_collapsed NOT NULL: client modal dong bo khong gui
    # truong nay (None) — tao dong moi phai mac dinh False, cap nhat
    # khong duoc ghi null/de len trang thai sidebar tren tai khoan
    # (merge push 500 live 11/12 18:06).
    w = seed_basic()
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[],
            states=[_state("study", updated=utc(2026, 12, 5))],
        )
    )
    assert out.study_states[0].sidebar_is_collapsed is False
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[],
            states=[
                _state(
                    "study",
                    updated=utc(2026, 12, 6),
                    sidebar_is_collapsed=True,
                )
            ],
        )
    )
    assert out.study_states[0].sidebar_is_collapsed is True
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[],
            states=[_state("study", updated=utc(2026, 12, 7))],
        )
    )
    assert out.study_states[0].sidebar_is_collapsed is True


def test_push_empty_returns_current_catalog():
    w = seed_basic()
    w.progress_row(USER1, word=w.w_akarui)
    out = run(w.sync.push(user_id=USER1, progress=[], states=[]))
    assert len(out.progress) == 1
    assert len(out.words) > 0


def test_push_validation():
    w = seed_basic()
    # Ca hai muc tieu / khong co muc tieu.
    with pytest.raises(ValidationError):
        run(
            w.sync.push(
                user_id=USER1,
                progress=[
                    ProgressPushItem(
                        word_id=w.w_akarui.id,
                        custom_word_id=uuid4(),
                        mastery_level="known",
                        last_marked_at=utc(2026, 12, 5),
                    )
                ],
                states=[],
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.sync.push(
                user_id=USER1,
                progress=[
                    ProgressPushItem(
                        mastery_level="known",
                        last_marked_at=utc(2026, 12, 5),
                    )
                ],
                states=[],
            )
        )
    # Mastery sai / thieu moc / naive / reps am.
    with pytest.raises(ValidationError):
        run(
            w.sync.push(
                user_id=USER1,
                progress=[_prog(word=w.w_akarui, mastery="sai")],
                states=[],
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.sync.push(
                user_id=USER1,
                progress=[
                    ProgressPushItem(
                        word_id=w.w_akarui.id,
                        mastery_level="known",
                        last_marked_at=None,
                    )
                ],
                states=[],
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.sync.push(
                user_id=USER1,
                progress=[
                    _prog(word=w.w_akarui, reps=-1),
                ],
                states=[],
            )
        )
    # State: thieu scope / thieu moc / write_mode sai / volume sai.
    with pytest.raises(ValidationError):
        run(
            w.sync.push(
                user_id=USER1, progress=[], states=[_state("")]
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.sync.push(
                user_id=USER1,
                progress=[],
                states=[StatePushItem(scope_key="A1-1")],
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.sync.push(
                user_id=USER1,
                progress=[],
                states=[_state("A1-1", write_mode="sai")],
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.sync.push(
                user_id=USER1,
                progress=[],
                states=[_state("A1-1", sound_volume=1.5)],
            )
        )
