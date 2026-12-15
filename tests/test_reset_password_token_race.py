"""Regression race dùng lại token đặt lại mật khẩu.

Cùng lớp bug race #943-#963 (16/12/2026): ``reset_password`` đọc
user theo hash token không khóa rồi kiểm hạn/hash trên bản chụp
cũ. Hai lượt song song cùng một link (bấm đúp / kẻ có link chạy
đua chính chủ) đều thấy token còn hiệu lực nên cả hai cùng đặt
được mật khẩu — lượt sau ghi đè mật khẩu người thắng, phá tính
dùng-một-lần của link, thay vì ``AuthenticationError`` như đường
tuần tự (link đã dùng thì hết tác dụng).

Mô phỏng race không cần Postgres: đọc thường trả bản chụp cũ
(token còn nguyên), đọc có khóa trả kết quả sau khi người thắng
commit (hash đã xóa nên tra theo hash không còn dòng nào).
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services.auth import DefaultAuthService
from app.services.errors import AuthenticationError
from tests.world import run

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)
TOKEN = "token-gia-race"
TOKEN_HASH = hashlib.sha256(TOKEN.encode()).hexdigest()


def _user(**over):
    base = dict(
        id=uuid.uuid4(), password_hash="hash-cu",
        reset_password_token_hash=TOKEN_HASH,
        reset_password_token_expired_at=NOW + timedelta(hours=1))
    base.update(over)
    return SimpleNamespace(**base)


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

    async def get_by_reset_token_hash(self, token_hash, *,
                                      for_update=False):
        assert token_hash == TOKEN_HASH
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


def test_reset_race_loser_rejected():
    stale = _user()
    # Người thắng đã commit: hash token bị xóa, tra có khóa theo
    # hash cũ không còn thấy dòng nào.
    users = StubUsers(stale, locked=None)
    refresh = StubRefresh()
    with pytest.raises(AuthenticationError):
        run(_svc(users, refresh).reset_password(
            token=TOKEN, new_password="Mat-khau-thua-1", now=NOW))
    # Người thua không ghi mật khẩu, không thu hồi phiên lần hai.
    assert users.updates == []
    assert refresh.deleted_for == []
    assert stale.password_hash == "hash-cu"
    assert users.locked_reads


def test_reset_normal_still_works():
    user = _user()
    users = StubUsers(stale=None, locked=user)
    refresh = StubRefresh()
    result = run(_svc(users, refresh).reset_password(
        token=TOKEN, new_password="Mat-khau-moi-1", now=NOW))
    assert result is user
    assert user.password_hash != "hash-cu"
    assert user.reset_password_token_hash is None
    assert user.reset_password_token_expired_at is None
    assert users.updates == [user]
    assert refresh.deleted_for == [user.id]
    assert users.locked_reads


def test_reset_expired_under_lock_rejected():
    user = _user(
        reset_password_token_expired_at=NOW - timedelta(minutes=1))
    users = StubUsers(stale=_user(), locked=user)
    refresh = StubRefresh()
    with pytest.raises(AuthenticationError):
        run(_svc(users, refresh).reset_password(
            token=TOKEN, new_password="Mat-khau-moi-1", now=NOW))
    assert users.updates == []
    assert refresh.deleted_for == []
