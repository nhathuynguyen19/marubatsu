"""Kep moc thoi gian client sync: state updated_at + pull_since.

Progress last_marked_at da kep tuong lai toi da server + 5 phut,
nhung state updated_at chua: dong ho may lech / client loi day
updated_at nam 9999 thi state thang newer-wins vinh vien, may khac
day state that luon thua. pull_since naive gay TypeError 500 khi so
voi stamp aware; pull_since tuong lai xa (watermark nhiem doc) tra
pull rong, bo sot thay doi may khac.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.services.errors import ValidationError
from app.services.sync import StatePushItem
from tests.world import USER1, run, seed_basic, utc


def test_state_updated_at_future_clamped_to_server_plus_5min():
    w = seed_basic()
    before = datetime.now(timezone.utc)
    out = run(w.sync.push(
        user_id=USER1, progress=[],
        states=[StatePushItem(
            scope_key="A1-1", guide_seen=True,
            updated_at=utc(9999, 12, 31),
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    assert len(out.study_states) == 1
    stored = out.study_states[0].updated_at
    assert stored is not None
    assert before <= stored <= before + timedelta(minutes=5, seconds=30)
    assert out.study_states[0].guide_seen is True


def test_state_updated_at_legit_past_unchanged():
    w = seed_basic()
    out = run(w.sync.push(
        user_id=USER1, progress=[],
        states=[StatePushItem(
            scope_key="A1-1", guide_seen=True,
            updated_at=utc(2026, 12, 5),
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    assert out.study_states[0].updated_at == utc(2026, 12, 5)


def test_pull_since_naive_rejected_not_typeerror():
    w = seed_basic()
    with pytest.raises(ValidationError):
        run(w.sync.push(
            user_id=USER1, progress=[], states=[], slim=True,
            pull_since=datetime(2026, 12, 1),  # naive, khong mui gio
        ))


def test_pull_since_future_poison_heals_full_pull():
    w = seed_basic()
    row = w.progress_row(
        USER1, word=w.w_takai, mastery_level="known",
        last_marked_at=utc(2026, 12, 1),
    )
    row.updated_at = utc(2026, 12, 10)
    poison = datetime.now(timezone.utc) + timedelta(days=365)
    out = run(w.sync.push(
        user_id=USER1, progress=[], states=[], slim=True,
        pull_since=poison,
    ))
    assert [r.word_id for r in out.progress] == [w.w_takai.id]
