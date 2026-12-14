"""Scope_key trang thai hoc thua khoang trang hai dau.

PK user_study_state la (user_id, scope_key): save/sync scope_key
" study " va "study" tao hai dong rieng, hai may lech vi tri hoc/
checkpoint; scope_key toan khoang trang truthy nen lot thanh dong
rac. Sau sua phai strip hai dau o save/get/reset + sync push,
toan khoang trang bi chan, khoang trang ben trong giu nguyen
(van la scope khac).
"""
from __future__ import annotations

import pytest

from app.services.errors import ValidationError
from app.services.sync import StatePushItem
from tests.world import USER1, run, seed_basic, utc


def test_save_get_reset_scope_key_whitespace_same_row():
    w = seed_basic()
    saved = run(w.study_state.save_state(
        USER1, "  study  ", checkpoint={"word_index": 3},
    ))
    assert saved.scope_key == "study"

    got = run(w.study_state.get_state(USER1, "study"))
    assert got is not None
    assert got.checkpoint == {"word_index": 3}
    got2 = run(w.study_state.get_state(USER1, "\tstudy\n"))
    assert got2 is not None
    assert got2.checkpoint == {"word_index": 3}

    # Save lai bang bien the khoang trang: cung mot dong, khong
    # tao dong thu hai.
    run(w.study_state.save_state(
        USER1, " study ", checkpoint={"word_index": 5},
    ))
    rows = run(w.study_state.list_states(USER1))
    assert [r.scope_key for r in rows] == ["study"]
    assert rows[0].checkpoint == {"word_index": 5}

    run(w.study_state.reset_state(USER1, "  study "))
    assert run(w.study_state.get_state(USER1, "study")) is None


def test_scope_key_all_whitespace_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError):
        run(w.study_state.save_state(USER1, "   "))
    with pytest.raises(ValidationError):
        run(w.sync.push(
            user_id=USER1, progress=[],
            states=[StatePushItem(
                scope_key=" \t\n", updated_at=utc(2026, 12, 10),
            )],
            slim=True,
        ))
    assert run(w.study_state.list_states(USER1)) == []


def test_sync_push_scope_key_whitespace_merges_same_row():
    w = seed_basic()
    run(w.study_state.save_state(
        USER1, "study", checkpoint={"word_index": 1},
    ))
    out = run(w.sync.push(
        user_id=USER1, progress=[],
        states=[StatePushItem(
            scope_key="  study ",
            checkpoint={"word_index": 9},
            updated_at=utc(2026, 12, 10),
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    assert [s.scope_key for s in out.study_states] == ["study"]
    rows = run(w.study_state.list_states(USER1))
    assert [r.scope_key for r in rows] == ["study"]
    assert rows[0].checkpoint == {"word_index": 9}

    # Khoang trang ben trong giu nguyen: scope khac han.
    run(w.study_state.save_state(USER1, "study a"))
    run(w.study_state.save_state(USER1, "study  a"))
    keys = sorted(
        r.scope_key for r in run(w.study_state.list_states(USER1))
    )
    assert keys == ["study", "study  a", "study a"]
