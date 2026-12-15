"""Regression race đổi username hai lượt song song né cooldown.

Cùng lớp bug race #943-#969 (16/12/2026): ``change_username`` đọc
user không khóa rồi kiểm cooldown 1 lần/ngày trên bản chụp cũ. Hai
lượt song song cùng một user đổi sang hai tên khác nhau đều thấy
``username_changed_at`` cũ nên cả hai cùng qua — lượt sau ghi đè tên
người thắng và đổi username hai lần trong một ngày, thay vì
``UsernameCooldownError`` như đường tuần tự.

Mô phỏng race không cần Postgres: đọc thường trả bản chụp cũ
(chưa từng đổi tên), đọc có khóa trả dòng sau khi người thắng
commit (username + username_changed_at của người thắng).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services.auth import DefaultAuthService
from app.services.errors import UsernameCooldownError
from tests.world import run


class FakeSession:
    def __init__(self):
        self.info = {}
        self.commits = 0
        self.rollbacks = 0

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def flush(self):
        pass


class StubUsers:
    """Đọc thường = bản chụp cũ; đọc có khóa = sau người thắng."""

    def __init__(self, stale, locked):
        self.stale = stale
        self.locked = locked
        self.locked_reads = 0
        self.updates = []

    async def get_by_id(self, user_id, *, for_update=False, **_kw):
        if for_update:
            self.locked_reads += 1
            return self.locked
        return self.stale

    async def get_by_username(self, username, **_kw):
        return None

    async def update(self, user):
        self.updates.append(user)
        return user


def _svc(users):
    return DefaultAuthService(
        FakeSession(), users=users, custom_words=None, progress=None,
        study_states=None, refresh_tokens=None, consents=None,
        mailer=None, secret_key="x" * 32)


def test_change_username_race_loser_hits_cooldown():
    uid = uuid.uuid4()
    stale = SimpleNamespace(
        id=uid, username="old_name", username_changed_at=None)
    # Người thắng đã commit: tên mới + mốc đổi là lúc này.
    changed_at = datetime.now(timezone.utc)
    locked = SimpleNamespace(
        id=uid, username="winner_name", username_changed_at=changed_at)
    users = StubUsers(stale, locked)
    with pytest.raises(UsernameCooldownError):
        run(_svc(users).change_username(
            user_id=uid, username="loser_name"))
    # Người thua không ghi đè tên/mốc đổi của người thắng.
    assert users.updates == []
    assert locked.username == "winner_name"
    assert locked.username_changed_at == changed_at
    assert users.locked_reads


def test_change_username_normal_still_works():
    uid = uuid.uuid4()
    user = SimpleNamespace(
        id=uid, username="old_name", username_changed_at=None)
    users = StubUsers(stale=None, locked=user)
    updated = run(_svc(users).change_username(
        user_id=uid, username="new_name"))
    assert updated.username == "new_name"
    assert updated.username_changed_at is not None
    assert users.updates == [user]
    assert users.locked_reads


def test_change_username_same_name_double_submit_noop():
    uid = uuid.uuid4()
    # Bấm đúp cùng tên: lượt thua thấy tên đã là tên đích trên dòng
    # khóa -> trả nguyên, không lỗi cooldown, không ghi thêm.
    locked = SimpleNamespace(
        id=uid, username="winner_name",
        username_changed_at=datetime.now(timezone.utc))
    stale = SimpleNamespace(
        id=uid, username="old_name", username_changed_at=None)
    users = StubUsers(stale, locked)
    updated = run(_svc(users).change_username(
        user_id=uid, username="winner_name"))
    assert updated.username == "winner_name"
    assert users.updates == []
