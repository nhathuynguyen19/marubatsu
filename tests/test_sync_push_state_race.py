"""Regression race sync push states trong lô atomic (tồn dư #948).

``save_state`` trực tiếp đã bọc race lưu lần đầu (#948), nhưng
đường ``POST /sync/push`` thì chưa: state scope mới thua race
insert PK (user_id, scope_key) với máy khác làm IntegrityError
nổi lên, cả lô (progress/custom/states còn lại) rollback và thử
lại nguyên lô tối đa 3 lần. Hai máy đẩy lặp lại cùng lúc thì
3 lần thử lại nguyên lô vẫn có thể cạn -> 500, và mỗi lần thử
lại phát lại toàn bộ lô. Đúng lớp sửa: savepoint từng mục
state — thua race chỉ rollback mục đó, đọc lại dòng người
thắng và gộp newer-wins như đường thường, phần còn lại của lô
giữ atomic, không rollback/phát lại.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import UserStudyState
from app.services.sync import ProgressPushItem, StatePushItem
from tests.fakes import FakeSession
from tests.world import USER1, run, seed_basic, utc


def _integrity() -> IntegrityError:
    orig = Exception(
        "duplicate key value violates unique constraint "
        '"user_study_state_pkey"'
    )
    orig.constraint_name = "user_study_state_pkey"  # type: ignore[attr-defined]
    return IntegrityError("INSERT ...", {}, orig)


class SavepointSession(FakeSession):
    """FakeSession + savepoint đếm số lần rollback từng mục."""

    def __init__(self, store):
        super().__init__(store)
        self.savepoints = 0
        self.savepoint_rollbacks = 0

    @asynccontextmanager
    async def begin_nested(self):
        # Không khôi phục store: dòng người thắng là transaction
        # máy khác đã commit, savepoint rollback không xóa nó;
        # insert thua race trong fake chưa kịp ghi dòng nào.
        self.savepoints += 1
        try:
            yield
        except Exception:
            self.savepoint_rollbacks += 1
            raise

    async def flush(self):
        pass


class RaceStateRepo:
    """Bọc repo thật: lần add đầu tiên thua race — dòng người
    thắng (máy khác vừa commit) lộ ra rồi ném IntegrityError."""

    def __init__(self, inner, winner, *, always_fail=False):
        self._inner = inner
        self._winner = winner
        self._always_fail = always_fail
        self.adds = 0

    def __getattr__(self, name):
        return getattr(self._inner, name)

    async def add(self, entity):
        self.adds += 1
        if self._always_fail:
            raise _integrity()
        if self.adds == 1:
            await self._inner.add(self._winner)
            raise _integrity()
        return await self._inner.add(entity)


def _world(winner, *, always_fail=False):
    w = seed_basic()
    w.session = SavepointSession(w.store)
    w.sync._session = w.session
    race = RaceStateRepo(
        w.study_states, winner, always_fail=always_fail
    )
    w.sync._study_states = race
    return w, race


def _winner(*, updated, checkpoint):
    return UserStudyState(
        user_id=USER1,
        scope_key="study",
        checkpoint=checkpoint,
        sidebar_is_collapsed=False,
        updated_at=updated,
    )


def _push(w, *, state_updated, checkpoint):
    return run(
        w.sync.push(
            user_id=USER1,
            progress=[
                ProgressPushItem(
                    word_id=w.w_akarui.id,
                    mastery_level="known",
                    last_marked_at=utc(2026, 12, 5),
                )
            ],
            states=[
                StatePushItem(
                    scope_key="study",
                    checkpoint=checkpoint,
                    updated_at=state_updated,
                )
            ],
            slim=True,
        )
    )


def test_push_state_race_newer_item_wins_without_batch_replay():
    # Máy khác thắng race với mốc cũ hơn mục đang đẩy: mục mới
    # hơn phải thắng trên dòng người thắng, progress trong lô
    # vẫn ghi đúng một lần, không rollback nguyên lô.
    w, race = _world(
        _winner(updated=utc(2026, 12, 4), checkpoint={"idx": 1})
    )
    out = _push(
        w, state_updated=utc(2026, 12, 5), checkpoint={"idx": 7}
    )
    assert len(out.study_states) == 1
    assert out.study_states[0].checkpoint == {"idx": 7}
    assert out.study_states[0].updated_at == utc(2026, 12, 5)
    assert len(out.progress) == 1
    assert w.session.rollbacks == 0
    assert w.session.savepoint_rollbacks == 1


def test_push_state_race_newer_winner_kept_without_batch_replay():
    # Người thắng mới hơn mục đang đẩy: giữ nguyên dòng người
    # thắng (newer-wins), progress trong lô vẫn ghi, không
    # rollback nguyên lô.
    w, race = _world(
        _winner(updated=utc(2026, 12, 6), checkpoint={"idx": 9})
    )
    out = _push(
        w, state_updated=utc(2026, 12, 5), checkpoint={"idx": 7}
    )
    assert len(out.study_states) == 1
    assert out.study_states[0].checkpoint == {"idx": 9}
    assert out.study_states[0].updated_at == utc(2026, 12, 6)
    assert len(out.progress) == 1
    assert w.session.rollbacks == 0
    assert w.session.savepoint_rollbacks == 1


def test_push_state_persistent_integrity_still_raises():
    # IntegrityError dai dẳng không có dòng người thắng: không
    # nuốt lỗi lạ, vẫn nổi lên sau các lần thử lại có giới hạn.
    w, race = _world(
        _winner(updated=utc(2026, 12, 4), checkpoint={"idx": 1}),
        always_fail=True,
    )
    with pytest.raises(IntegrityError):
        _push(
            w, state_updated=utc(2026, 12, 5), checkpoint={"idx": 7}
        )
    assert race.adds >= 2
