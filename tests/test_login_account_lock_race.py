"""Regression race đăng nhập chạy đua khóa tài khoản/hạ vai.

Cùng lớp bug race #943-#978 (16/12/2026): ``login`` đọc user
không khóa, kiểm ``is_activated``/vai trên bản chụp cũ rồi mới
``await`` kiểm mật khẩu (bcrypt). Admin khóa tài khoản (thu hồi
refresh) hoặc hạ vai song song commit trong lúc đó thì login vẫn
cấp refresh token mới sau lượt thu hồi — token sống sót qua khóa
(dùng được khi mở khóa lại) và access token mang vai cũ, thay vì
bị chặn / cấp đúng vai mới như đường tuần tự.

Mô phỏng race không cần Postgres: đọc thường trả bản chụp cũ
(còn kích hoạt, vai admin), đọc có khóa trả dòng sau khi người
thắng commit (đã khóa / đã hạ vai / hash đã đổi).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services.auth import DefaultAuthService, _hash_password
from app.services.errors import AccountLockedError, AuthenticationError
from tests.world import run

PASSWORD = "Matkhau1!"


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


def _user(uid, **over):
    base = dict(
        id=uid,
        email="race@x.co",
        username="raceuser",
        password_hash=_hash_password(PASSWORD),
        is_activated=True,
        email_verified_at=datetime.now(timezone.utc),
        role="admin",
    )
    base.update(over)
    return SimpleNamespace(**base)


class StubUsers:
    """Đọc thường = bản chụp cũ; đọc có khóa = sau người thắng."""

    def __init__(self, stale, locked):
        self.stale = stale
        self.locked = locked
        self.locked_reads = 0

    async def get_by_email(self, email, **_kw):
        return self.stale

    async def get_by_username(self, username, **_kw):
        return self.stale

    async def get_by_id(self, user_id, *, for_update=False, **_kw):
        if for_update:
            self.locked_reads += 1
            return self.locked
        return self.stale


class StubRefresh:
    def __init__(self):
        self.added = []

    async def add(self, row):
        self.added.append(row)
        return row


class StubStates:
    async def get_by_user_scope(self, user_id, scope):
        return None


def _svc(users, refresh):
    return DefaultAuthService(
        FakeSession(), users=users, custom_words=None, progress=None,
        study_states=StubStates(), refresh_tokens=refresh,
        consents=None, mailer=None, secret_key="x" * 32)


def test_login_race_account_locked_no_token_issued():
    uid = uuid.uuid4()
    stale = _user(uid)
    # Admin khóa tài khoản + thu hồi refresh đã commit trong lúc
    # login đang kiểm mật khẩu trên bản chụp cũ.
    locked = _user(uid, is_activated=False,
                   password_hash=stale.password_hash)
    users = StubUsers(stale, locked)
    refresh = StubRefresh()
    with pytest.raises(AccountLockedError):
        run(_svc(users, refresh).login(
            email="race@x.co", password=PASSWORD))
    # Không cấp refresh token sống sót qua lượt khóa/thu hồi.
    assert refresh.added == []
    assert users.locked_reads


def test_login_race_role_demoted_issues_new_role():
    uid = uuid.uuid4()
    stale = _user(uid)
    locked = _user(uid, role="user",
                   password_hash=stale.password_hash)
    users = StubUsers(stale, locked)
    refresh = StubRefresh()
    result = run(_svc(users, refresh).login(
        email="race@x.co", password=PASSWORD))
    assert result.roles == ["user"]
    assert len(refresh.added) == 1
    assert users.locked_reads


def test_login_race_password_changed_old_password_rejected():
    uid = uuid.uuid4()
    stale = _user(uid)
    # Chính chủ/Admin đặt lại mật khẩu đã commit: mật khẩu cũ
    # không còn đúng trên dòng khóa.
    locked = _user(uid, password_hash=_hash_password("Matkhaumoi1!"))
    users = StubUsers(stale, locked)
    refresh = StubRefresh()
    with pytest.raises(AuthenticationError):
        run(_svc(users, refresh).login(
            email="race@x.co", password=PASSWORD))
    assert refresh.added == []
    assert users.locked_reads


def test_login_normal_still_works():
    uid = uuid.uuid4()
    user = _user(uid)
    users = StubUsers(stale=user, locked=user)
    refresh = StubRefresh()
    result = run(_svc(users, refresh).login(
        email="race@x.co", password=PASSWORD))
    assert result.access_token and result.refresh_token
    assert result.roles == ["admin"]
    assert len(refresh.added) == 1
    assert users.locked_reads
