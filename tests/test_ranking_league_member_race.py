"""Regression race tạo league member xếp hạng lần đầu trong tuần.

Cùng lớp bug race #943-#946 (16/12/2026): ``ensure_league_member``
đọc member tuần hiện tại, chưa có thì insert; hai request xếp hạng
đầu tuần cùng lúc (hai máy / bấm đúp / reload song song) cùng thấy
trống, cùng insert PK (user_id, week_key); người thua ném
IntegrityError thô -> 500 thay vì đọc lại dòng người thắng.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import RankingLeagueMember
from app.services import ranking as ranking_svc
from tests.world import run

NOW = datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc)


def _integrity() -> IntegrityError:
    orig = Exception(
        "duplicate key value violates unique constraint "
        '"ranking_league_members_pkey"'
    )
    orig.constraint_name = "ranking_league_members_pkey"  # type: ignore[attr-defined]
    return IntegrityError("INSERT ...", {}, orig)


class _Counts:
    def all(self):
        return []


class RaceSession:
    """Người thua race: kiểm trước trống, flush thua, sau đó
    dòng người thắng mới lộ ra."""

    def __init__(self, winner):
        self.winner = winner
        self.lost = False
        self.rollbacks = 0
        self.added = []

    async def get(self, model, key):
        if self.lost and key == (self.winner.user_id, self.winner.week_key):
            return self.winner
        return None

    async def scalar(self, stmt):
        return None

    async def execute(self, stmt):
        return _Counts()

    def add(self, member):
        self.added.append(member)

    async def flush(self):
        self.lost = True
        raise _integrity()

    async def rollback(self):
        self.rollbacks += 1


def test_first_league_member_race_returns_winner():
    user_id = uuid.uuid4()
    wk = ranking_svc.week_key(ranking_svc.local_date(NOW))
    winner = RankingLeagueMember(
        user_id=user_id, week_key=wk, league=0, group_no=0
    )
    session = RaceSession(winner)
    member = run(ranking_svc.ensure_league_member(session, user_id, NOW))
    assert member is winner
    assert session.rollbacks == 1


def test_league_member_race_keeps_winner_league_and_group():
    # Người thắng có thể đã rollover league/nhóm khác tính toán
    # của người thua; phải trả nguyên dòng người thắng, không
    # ghi đè league/group_no.
    user_id = uuid.uuid4()
    wk = ranking_svc.week_key(ranking_svc.local_date(NOW))
    winner = RankingLeagueMember(
        user_id=user_id, week_key=wk, league=2, group_no=3
    )
    session = RaceSession(winner)
    member = run(ranking_svc.ensure_league_member(session, user_id, NOW))
    assert (member.league, member.group_no) == (2, 3)


def test_league_member_integrity_without_winner_reraises():
    # IntegrityError mà đọc lại không thấy dòng người thắng thì
    # ném tiếp lỗi gốc, không đoán/không nuốt lỗi lạ.
    user_id = uuid.uuid4()
    session = RaceSession(
        SimpleNamespace(user_id=uuid.uuid4(), week_key="khac")
    )
    with pytest.raises(IntegrityError):
        run(ranking_svc.ensure_league_member(session, user_id, NOW))
    assert session.rollbacks == 1
