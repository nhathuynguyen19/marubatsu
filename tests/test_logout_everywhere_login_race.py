"""Regression race đăng xuất mọi máy chạy đua đăng nhập.

Cùng lớp bug race #943-#979 (16/12/2026): ``login`` khóa dòng
user trước khi cấp refresh token, nhưng ``logout_everywhere``
xóa refresh token theo user mà không khóa dòng user. Đăng nhập
song song (đang kiểm mật khẩu / vừa chèn token chưa commit) thì
lượt xóa không thấy token mới, commit xong token vẫn sống —
đăng xuất mọi máy không đá được phiên vừa mở như đường tuần tự
(logout sau login thì xóa cả token đó).

Mô phỏng race không cần Postgres: ghi thứ tự thao tác, lượt xóa
chỉ được chạy sau khi đã khóa dòng user (cùng khóa login giữ
lúc cấp token nên hai lượt tuần tự hóa).
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from app.services.auth import DefaultAuthService
from tests.world import run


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
    def __init__(self, order):
        self.order = order

    async def get_by_id(self, user_id, *, for_update=False, **_kw):
        if for_update:
            self.order.append("lock_user")
        return SimpleNamespace(id=user_id)


class StubRefresh:
    def __init__(self, order):
        self.order = order

    async def delete_by_user(self, user_id):
        self.order.append("delete_refresh")
        return 2


def _svc(order):
    return DefaultAuthService(
        FakeSession(), users=StubUsers(order), custom_words=None,
        progress=None, study_states=None,
        refresh_tokens=StubRefresh(order),
        consents=None, mailer=None, secret_key="x" * 32)


def test_logout_everywhere_locks_user_before_deleting_refresh():
    order = []
    count = run(_svc(order).logout_everywhere(user_id=uuid.uuid4()))
    assert count == 2
    # Khóa dòng user trước khi xóa: login song song đang giữ khóa
    # lúc cấp token thì logout chờ login commit rồi xóa cả token
    # mới; login đến sau thì chờ logout xong mới cấp.
    assert order == ["lock_user", "delete_refresh"]


def test_logout_everywhere_still_returns_deleted_count():
    order = []
    assert run(_svc(order).logout_everywhere(
        user_id=uuid.uuid4())) == 2
