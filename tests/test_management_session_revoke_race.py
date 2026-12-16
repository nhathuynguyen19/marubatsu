"""Regression race mở phiên quản lý chạy đua thu hồi quyền.

Cùng lớp bug race #943-#992 (16/12/2026): ``_open_session``
chèn phiên quản lý (và ``step_up`` chèn máy tin cậy) mà không
khóa dòng user, trong khi mọi đường thu hồi (thu hồi/hạ vai,
khóa/xóa tài khoản, đăng xuất mọi máy, đổi/đặt lại mật khẩu)
khóa dòng user rồi mới ``revoke_management_access`` cập nhật
theo user. Phiên/máy tin cậy vừa chèn chưa commit không bị lượt
thu hồi song song nhìn thấy nên sống sót qua thu hồi; cấp lại
Manager sau đó thì ``role_snapshot``/``role_at_grant`` khớp lại
và phiên cũ hồi sinh. Reset 2FA cũng không khóa dòng user nên
mở qua máy tin cậy song song sống sót qua reset. Tuần tự thì
mở sau thu hồi bị chặn vì vai đã mất.

Mô phỏng race không cần Postgres: đọc user có khóa trả trạng
thái sau khi người thắng (thu hồi) commit.
"""

from __future__ import annotations

import hashlib
import uuid
from types import SimpleNamespace

import pytest

from app.models import User
from app.services.errors import StepUpRequiredError
from app.services.manager_security import ManagerSecurityService
from tests.world import run

RAW = "trusted-token-gia"


def _digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _user(role="manager"):
    return SimpleNamespace(
        id=uuid.uuid4(), role=role, username="qa-gia",
        is_deleted=False, is_activated=True)


class FakeSession:
    """get(User, for_update) = trạng thái sau người thắng commit."""

    def __init__(self, *, fresh_user=None, device=None):
        self.fresh_user = fresh_user
        self.device = device
        self.user_locks = 0
        self.events = []
        self.added = []
        self.commits = 0
        self.info = {}

    async def get(self, model, _key, **kw):
        if model is User and kw.get("with_for_update"):
            self.user_locks += 1
            self.events.append("user_lock")
            return self.fresh_user
        return None

    async def scalar(self, _stmt):
        self.events.append("device_lock")
        return self.device

    async def scalars(self, _stmt):
        return SimpleNamespace(all=lambda: [])

    async def execute(self, stmt):
        if "pg_advisory" in str(stmt):
            self.events.append("advisory_lock")
        else:
            self.events.append("revoke_update")
        return SimpleNamespace(rowcount=1)

    def add(self, row):
        self.added.append(row)

    async def flush(self):
        pass

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass

    async def refresh(self, _row):
        pass


def test_open_session_loser_vs_role_revoke_blocked():
    stale = _user("manager")
    # Người thắng đã thu hồi vai Manager và commit trước khi
    # lượt mở phiên lấy được khóa dòng user.
    fresh = _user("user")
    fresh.id = stale.id
    session = FakeSession(fresh_user=fresh)
    svc = ManagerSecurityService(session)
    with pytest.raises(StepUpRequiredError):
        run(svc._open_session(stale, via_trusted=False))
    # Không chèn phiên sống sót qua thu hồi để hồi sinh khi
    # cấp lại Manager.
    assert session.added == []
    assert session.user_locks


def test_trusted_open_loser_vs_revoke_blocked_before_rotation():
    stale = _user("manager")
    fresh = _user("user")
    fresh.id = stale.id
    device = SimpleNamespace(
        id=uuid.uuid4(), user_id=stale.id,
        token_hash=_digest(RAW), previous_token_hash=None,
        previous_valid_until=None, revoked_at=None,
        revoke_reason=None, role_at_grant="manager",
        last_used_at=None)
    session = FakeSession(fresh_user=fresh, device=device)
    svc = ManagerSecurityService(session)
    with pytest.raises(StepUpRequiredError):
        run(svc.open_via_trusted(stale, RAW))
    # Khóa user trước device (thứ tự khớp đường thu hồi vai:
    # user -> device) và không xoay token/mở phiên.
    assert session.events == ["user_lock"]
    assert device.token_hash == _digest(RAW)
    assert session.added == []
    assert session.commits == 0


def test_open_session_normal_still_works():
    stale = _user("manager")
    fresh = _user("manager")
    fresh.id = stale.id
    session = FakeSession(fresh_user=fresh)
    svc = ManagerSecurityService(session)
    raw, row = run(svc._open_session(stale, via_trusted=True))
    assert raw
    assert row.role_snapshot == "manager"
    assert session.user_locks
