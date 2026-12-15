"""Regression race mất admin cuối cùng.

Cùng lớp bug race #943-#965 (16/12/2026): bốn đường làm giảm số
admin (tự xóa tài khoản, Admin xóa mềm, hạ vai, khóa tài khoản)
đều kiểm "còn admin khác không" trên bản chụp không khóa. Hai
Admin cuối cùng chạy song song (A hạ vai B trong lúc B hạ vai A,
hoặc cả hai cùng tự xóa) đều thấy còn admin kia nên cả hai cùng
qua — hệ thống còn 0 admin, trái bất biến "luôn phải còn ít nhất
1 admin" mà đường tuần tự giữ.

Mô phỏng race không cần Postgres: đọc thường trả bản chụp cũ
(cả hai còn admin), đọc có khóa trả trạng thái sau khi người
thắng commit (chỉ còn một admin).
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import bcrypt
import pytest

from app.services.auth import DefaultAuthService
from app.services.errors import ForbiddenError
from tests.world import run

PASSWORD = "mat-khau-qa-123"
PASSWORD_HASH = bcrypt.hashpw(
    PASSWORD.encode(), bcrypt.gensalt(rounds=4)
).decode()


def _user(role="admin", **over):
    base = dict(
        id=uuid.uuid4(), role=role, role_version=1,
        is_deleted=False, is_activated=True,
        password_hash=PASSWORD_HASH)
    base.update(over)
    return SimpleNamespace(**base)


class FakeSession:
    def __init__(self):
        self.info = {}
        self.commits = 0
        self.rollbacks = 0

    async def execute(self, _stmt, _params=None):
        return SimpleNamespace(rowcount=0)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def flush(self):
        pass


class StubUsers:
    """Đọc thường = bản chụp cũ; đọc có khóa = sau người thắng."""

    def __init__(self, stale, fresh, fresh_admins):
        self.stale = {u.id: u for u in stale}
        self.fresh = {u.id: u for u in fresh}
        self.fresh_admins = fresh_admins
        self.locked_reads = 0
        self.updates = []
        self.hard_deleted = []

    async def get_by_id(self, user_id, *, include_deleted=False,
                        include_inactive=False, for_update=False):
        if for_update:
            self.locked_reads += 1
            return self.fresh.get(user_id)
        return self.stale.get(user_id)

    async def list(self, *, offset=0, limit=100,
                   include_deleted=False, include_inactive=False):
        return list(self.stale.values())

    async def list_admins_for_update(self):
        self.locked_reads += 1
        return list(self.fresh_admins)

    async def update(self, user):
        self.updates.append(user)
        return user

    async def hard_delete(self, user):
        self.hard_deleted.append(user)


def _svc(users):
    return DefaultAuthService(
        FakeSession(), users=users, custom_words=None, progress=None,
        study_states=None, refresh_tokens=None, consents=None,
        mailer=None, secret_key="x" * 32)


def test_demote_loser_keeps_last_admin():
    # A và B là hai admin cuối; B thắng race hạ A xuống user.
    # A (bản chụp cũ vẫn admin) hạ B: phải bị chặn, B giữ admin.
    a_stale, b_stale = _user(), _user()
    a_fresh = _user(role="user", id=a_stale.id)
    b_fresh = _user(id=b_stale.id)
    users = StubUsers(
        stale=[a_stale, b_stale], fresh=[a_fresh, b_fresh],
        fresh_admins=[b_fresh])
    with pytest.raises(ForbiddenError):
        run(_svc(users).set_user_role(
            admin_id=a_stale.id, user_id=b_stale.id, role="user"))
    assert users.updates == []
    assert b_fresh.role == "admin"
    assert users.locked_reads


def test_delete_own_loser_keeps_last_admin():
    # B thắng race tự xóa; A là admin cuối còn lại, tự xóa phải
    # bị chặn thay vì xóa nốt admin cuối.
    a_stale, b_stale = _user(), _user()
    a_fresh = _user(id=a_stale.id)
    users = StubUsers(
        stale=[a_stale, b_stale], fresh=[a_fresh],
        fresh_admins=[a_fresh])
    with pytest.raises(ForbiddenError):
        run(_svc(users).delete_own_account(
            user_id=a_stale.id, password=PASSWORD))
    assert users.hard_deleted == []
    assert users.locked_reads


def test_demote_normal_still_works():
    # Còn admin khác thật: hạ vai vẫn đạt như cũ.
    a, b, c = _user(), _user(), _user()
    users = StubUsers(
        stale=[a, b, c], fresh=[a, b, c], fresh_admins=[a, b, c])
    result = run(_svc(users).set_user_role(
        admin_id=a.id, user_id=b.id, role="user"))
    assert result is b
    assert b.role == "user"
    assert users.updates == [b]
