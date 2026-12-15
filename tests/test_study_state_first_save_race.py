"""Regression race lưu trạng thái học lần đầu (scope mới).

Cùng lớp bug race #943-#947 (16/12/2026): ``save_state`` kiểm
dòng (user_id, scope_key) trước, chưa có thì insert PK tổ hợp;
hai máy / bấm đúp cùng lưu checkpoint scope mới (vd máy mới đăng
nhập + máy cũ đang học) cùng thấy trống, cùng insert; người thua
ném IntegrityError thô -> 500 thay vì áp trường của mình lên dòng
người thắng như đường cập nhật thường.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import UserStudyState
from app.services.study_state import DefaultStudyStateService
from tests.world import run


def _integrity() -> IntegrityError:
    orig = Exception(
        "duplicate key value violates unique constraint "
        '"user_study_state_pkey"'
    )
    orig.constraint_name = "user_study_state_pkey"  # type: ignore[attr-defined]
    return IntegrityError("INSERT ...", {}, orig)


class RaceSession:
    def __init__(self):
        self.info: dict = {}
        self.commits = 0
        self.rollbacks = 0

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def flush(self):
        pass


class RaceRepo:
    """Người thua race: kiểm trước trống, upsert thua, sau đó
    dòng người thắng mới lộ ra."""

    def __init__(self, winner, *, always_fail=False):
        self.winner = winner
        self.always_fail = always_fail
        self.lost = False
        self.upserts = 0

    async def lock_create(self, user_id):
        # Người thắng chưa commit lúc xin khóa (insert chen sau
        # khóa) nên vẫn thua IntegrityError ở upsert: lưới thử
        # lại một lần của save_state vẫn phải đúng.
        return None

    async def get_by_user_scope(self, user_id, scope_key):
        if self.lost and (user_id, scope_key) == (
            self.winner.user_id, self.winner.scope_key
        ):
            return self.winner
        return None

    async def list_by_user(self, user_id, *, offset=0, limit=100):
        return [self.winner] if self.lost else []

    async def upsert(self, state):
        self.upserts += 1
        if self.always_fail or not self.lost:
            self.lost = True
            raise _integrity()
        return state


def _service(repo):
    session = RaceSession()
    return DefaultStudyStateService(session, study_states=repo), session


def test_first_save_race_applies_fields_onto_winner():
    user_id = uuid.uuid4()
    winner = UserStudyState(
        user_id=user_id, scope_key="study",
        checkpoint={"word_index": 1}, sidebar_is_collapsed=True,
        selected_lesson_ids=["lesson-a"],
    )
    repo = RaceRepo(winner)
    service, session = _service(repo)
    saved = run(service.save_state(
        user_id, "study", checkpoint={"word_index": 7},
    ))
    assert saved is winner
    # Trường người thua gửi được áp lên dòng người thắng;
    # trường không gửi giữ nguyên của người thắng.
    assert winner.checkpoint == {"word_index": 7}
    assert winner.sidebar_is_collapsed is True
    assert winner.selected_lesson_ids == ["lesson-a"]
    assert repo.upserts == 2
    assert session.rollbacks == 1
    assert session.commits == 1


def test_first_save_race_guide_seen_merges_winner_checkpoint():
    user_id = uuid.uuid4()
    winner = UserStudyState(
        user_id=user_id, scope_key="study",
        checkpoint={"word_index": 3},
    )
    repo = RaceRepo(winner)
    service, _session = _service(repo)
    saved = run(service.save_state(user_id, "study", guide_seen=True))
    assert saved is winner
    assert winner.checkpoint == {"word_index": 3, "guide_seen": True}


def test_first_save_persistent_integrity_error_reraised():
    user_id = uuid.uuid4()
    winner = UserStudyState(user_id=user_id, scope_key="study")
    repo = RaceRepo(winner, always_fail=True)
    service, session = _service(repo)
    with pytest.raises(IntegrityError):
        run(service.save_state(
            user_id, "study", checkpoint={"word_index": 1},
        ))
    # Thử lại đúng một lần, không lặp vô hạn / nuốt lỗi lạ.
    assert repo.upserts == 2
    assert session.commits == 0
