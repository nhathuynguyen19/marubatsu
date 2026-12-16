"""Regression race replay mã 2FA step-up Manager/Admin.

Cùng lớp bug race #943-#966 (16/12/2026): ``_verify_code`` và
``enroll_confirm`` đọc dòng credential không khóa rồi kiểm
``last_used_step``/recovery code/pending trên bản chụp cũ. Hai
lượt song song cùng một mã TOTP (hoặc cùng recovery code) đều
qua: chống replay bị phá, hai phiên quản lý cùng mở; đếm lần
sai song song ghi đè nhau nên dò mã song song né được khóa tạm;
bấm đúp enroll-confirm phát recovery code + audit hai lần.

Mô phỏng race không cần Postgres: đọc thường trả bản chụp cũ,
đọc có khóa trả trạng thái sau khi người thắng commit.
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.models import User
from app.services.errors import ValidationError
from app.services.manager_security import (
    ManagerSecurityService, encrypt_secret, totp_code)
from tests.world import run

NOW = datetime.now(timezone.utc)
SECRET = b"x" * 20


def _user():
    return SimpleNamespace(
        id=uuid.uuid4(), role="manager", username="qa-gia",
        is_deleted=False, is_activated=True)


def _cred(user, **over):
    base = dict(
        user_id=user.id, enabled_at=NOW,
        secret_ciphertext=encrypt_secret(SECRET),
        pending_ciphertext=None, pending_expires_at=None,
        locked_until=None, failed_attempts=0, last_used_step=None)
    base.update(over)
    return SimpleNamespace(**base)


class FakeSession:
    """Đọc thường = bản chụp cũ; đọc có khóa = sau người thắng."""

    def __init__(self, stale, locked, recovery_row=None, user=None):
        self.user = user
        self.stale = stale
        self.locked = locked
        self.recovery_row = recovery_row
        self.locked_reads = 0
        self.added = []
        self.commits = 0
        self.info = {}

    async def get(self, model, _key, **kw):
        if model is User:
            # Khóa dòng user trước khi mở phiên (race thu hồi).
            return self.user
        if kw.get("with_for_update"):
            self.locked_reads += 1
            return self.locked
        return self.stale

    async def scalar(self, _stmt):
        # Recovery code còn dùng được chỉ trên bản chụp cũ; người
        # thắng đã đốt nên tra sau khóa không còn dòng nào.
        return None if self.locked_reads else self.recovery_row

    async def scalars(self, _stmt):
        return SimpleNamespace(all=lambda: [])

    async def execute(self, _stmt):
        # Advisory lock trần phiên quản lý: no-op trong fake.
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

    @property
    def sessions_opened(self):
        return [r for r in self.added
                if type(r).__name__ == "ManagementSession"]


def test_totp_replay_race_loser_rejected():
    user = _user()
    step = int(time.time()) // 30
    code = totp_code(SECRET, step)
    stale = _cred(user)
    # Người thắng đã dùng đúng mã này và commit last_used_step.
    locked = _cred(user, last_used_step=step)
    session = FakeSession(stale, locked)
    svc = ManagerSecurityService(session)
    with pytest.raises(ValidationError):
        run(svc.step_up(user, code))
    # Người thua không mở phiên; lần sai đếm trên dòng đã khóa.
    assert session.sessions_opened == []
    assert locked.failed_attempts == 1
    assert stale.failed_attempts == 0
    assert session.locked_reads


def test_recovery_code_race_loser_rejected():
    user = _user()
    stale = _cred(user)
    locked = _cred(user)
    recovery_row = SimpleNamespace(used_at=None)
    session = FakeSession(stale, locked, recovery_row=recovery_row)
    svc = ManagerSecurityService(session)
    with pytest.raises(ValidationError):
        run(svc.step_up(user, "ABCD-EFGH-JKMN"))
    assert session.sessions_opened == []
    assert recovery_row.used_at is None
    assert session.locked_reads


def test_enroll_confirm_race_loser_rejected():
    user = _user()
    step = int(time.time()) // 30
    code = totp_code(SECRET, step)
    stale = _cred(
        user, enabled_at=None, secret_ciphertext=None,
        pending_ciphertext=encrypt_secret(SECRET),
        pending_expires_at=NOW + timedelta(minutes=5))
    # Người thắng đã confirm: pending đã bị xóa, 2FA đã bật.
    locked = _cred(user)
    session = FakeSession(stale, locked)
    svc = ManagerSecurityService(session)
    with pytest.raises(ValidationError):
        run(svc.enroll_confirm(user, code))
    # Không phát recovery code/audit lần hai, không commit.
    assert session.added == []
    assert session.commits == 0
    assert session.locked_reads


def test_step_up_normal_still_works():
    user = _user()
    step = int(time.time()) // 30
    code = totp_code(SECRET, step)
    locked = _cred(user)
    session = FakeSession(stale=locked, locked=locked, user=user)
    svc = ManagerSecurityService(session)
    out = run(svc.step_up(user, code))
    assert out["session_token"]
    assert locked.last_used_step == step
    assert len(session.sessions_opened) == 1
