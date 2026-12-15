"""Regression race đổi mật khẩu hai lượt song song.

Cùng lớp bug race #943-#968 (16/12/2026): ``change_password`` đọc
user không khóa rồi kiểm mật khẩu hiện tại trên bản chụp cũ. Hai
lượt song song cùng biết mật khẩu hiện tại (chính chủ đổi để đá kẻ
lộ mật khẩu, kẻ đó chạy đua đổi sang mật khẩu của mình) đều qua
kiểm tra nên cả hai cùng đổi được — lượt sau ghi đè mật khẩu người
thắng và thu hồi phiên lần hai, thay vì ``AuthenticationError`` như
đường tuần tự (mật khẩu hiện tại đã bị người thắng đổi mất).

Mô phỏng race không cần Postgres: đọc thường trả bản chụp cũ (hash
mật khẩu cũ), đọc có khóa trả dòng sau khi người thắng commit
(hash đã là mật khẩu mới của người thắng).
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from app.services.auth import DefaultAuthService, _hash_password
from app.services.errors import AuthenticationError
from tests.world import run

OLD = "Matkhaucu1!"
WINNER = "Matkhauthang1!"
LOSER = "Matkhauthua1!"


class FakeSession:
    def __init__(self):
        self.info = {}
        self.commits = 0
        self.rollbacks = 0

    async def execute(self, _stmt):
        return SimpleNamespace(rowcount=0)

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

    async def update(self, user):
        self.updates.append(user)
        return user


class StubRefresh:
    def __init__(self):
        self.deleted_for = []

    async def delete_by_user(self, user_id):
        self.deleted_for.append(user_id)
        return 0


def _svc(users, refresh):
    return DefaultAuthService(
        FakeSession(), users=users, custom_words=None, progress=None,
        study_states=None, refresh_tokens=refresh, consents=None,
        mailer=None, secret_key="x" * 32)


def test_change_password_race_loser_rejected():
    uid = uuid.uuid4()
    stale = SimpleNamespace(id=uid, password_hash=_hash_password(OLD))
    # Người thắng đã commit: hash đã là mật khẩu mới của họ.
    winner_hash = _hash_password(WINNER)
    locked = SimpleNamespace(id=uid, password_hash=winner_hash)
    users = StubUsers(stale, locked)
    refresh = StubRefresh()
    with pytest.raises(AuthenticationError):
        run(_svc(users, refresh).change_password(
            user_id=uid, current_password=OLD, new_password=LOSER))
    # Người thua không ghi đè mật khẩu người thắng, không thu hồi
    # phiên lần hai.
    assert users.updates == []
    assert refresh.deleted_for == []
    assert locked.password_hash == winner_hash
    assert users.locked_reads


def test_change_password_normal_still_works():
    uid = uuid.uuid4()
    user = SimpleNamespace(id=uid, password_hash=_hash_password(OLD))
    users = StubUsers(stale=None, locked=user)
    refresh = StubRefresh()
    run(_svc(users, refresh).change_password(
        user_id=uid, current_password=OLD, new_password=WINNER))
    assert user.password_hash != _hash_password(OLD)
    assert users.updates == [user]
    assert refresh.deleted_for == [uid]
    assert users.locked_reads


def test_change_password_wrong_current_under_lock_rejected():
    uid = uuid.uuid4()
    user = SimpleNamespace(id=uid, password_hash=_hash_password(OLD))
    users = StubUsers(stale=user, locked=user)
    refresh = StubRefresh()
    with pytest.raises(AuthenticationError):
        run(_svc(users, refresh).change_password(
            user_id=uid, current_password="Saimatkhau1!",
            new_password=WINNER))
    assert users.updates == []
    assert refresh.deleted_for == []
