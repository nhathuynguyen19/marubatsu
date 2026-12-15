"""Regression race reset 2FA hộ (reset-totp) song song.

Cùng lớp bug race #943-#983 (16/12/2026): ``reset_totp`` đọc
credential không khóa (``_credential(create=True)``) trong khi
``enroll_start``/``enroll_confirm``/``_verify_code`` đã khóa dòng
credential (#968/#983). Reset chạy đua enroll-confirm/step-up:
lượt reset kiểm/ghi trên bản chụp cũ, thu hồi phiên quản lý
trước khi người thắng commit nên phiên vừa mở sống sót qua reset,
recovery code người thắng vừa phát không bị đốt. Hai Admin reset
cùng một target chưa có dòng credential song song cùng insert
PK ``user_id`` — người thua thành IntegrityError 500.

Mô phỏng race không cần Postgres: đọc thường trả bản chụp cũ,
đọc có khóa trả trạng thái sau khi người thắng commit.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from app.models import User, UserTotpCredential
from app.services.manager_security import ManagerSecurityService
from tests.world import run

NOW = datetime.now(timezone.utc)


def _actor():
    return SimpleNamespace(
        id=uuid.uuid4(), role="admin", username="qa-admin",
        is_deleted=False)


def _target():
    return SimpleNamespace(
        id=uuid.uuid4(), role="manager", username="qa-gia",
        is_deleted=False)


def _cred(target, **over):
    base = dict(
        user_id=target.id, enabled_at=NOW,
        secret_ciphertext="winner-secret",
        pending_ciphertext=None, pending_expires_at=None,
        locked_until=None, failed_attempts=0, last_used_step=7)
    base.update(over)
    return SimpleNamespace(**base)


class FakeSession:
    """Đọc thường = bản chụp cũ; đọc có khóa = sau người thắng."""

    def __init__(self, target, stale, locked, codes=()):
        self.target = target
        self.stale = stale
        self.locked = locked
        self.codes = list(codes)
        self.locked_reads = 0
        self.advisory_locks = 0
        self.events = []
        self.added = []
        self.commits = 0
        self.info = {}

    async def get(self, model, _key, **kw):
        if model is User:
            return self.target
        if kw.get("with_for_update"):
            self.locked_reads += 1
            self.events.append("credential_lock")
            return self.locked
        return self.stale

    async def scalars(self, stmt):
        if "totp_recovery_codes" in str(stmt):
            return SimpleNamespace(all=lambda: list(self.codes))
        return SimpleNamespace(all=lambda: [])

    async def execute(self, stmt):
        if "pg_advisory" in str(stmt):
            self.advisory_locks += 1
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

    @property
    def credentials_added(self):
        return [r for r in self.added
                if isinstance(r, UserTotpCredential)]


def test_reset_loser_vs_winner_clears_winner_credential():
    actor, target = _actor(), _target()
    stale = _cred(target, secret_ciphertext="stale-secret")
    # Người thắng (enroll-confirm/step-up) đã commit credential
    # mới + recovery code mới trước khi reset lấy được khóa.
    locked = _cred(target)
    codes = [SimpleNamespace(used_at=None),
             SimpleNamespace(used_at=None)]
    session = FakeSession(target, stale, locked, codes)
    svc = ManagerSecurityService(session)
    run(svc.reset_totp(actor, target.id, "mất máy"))
    # Reset phải xóa credential người thắng (không phải bản chụp
    # cũ), đốt recovery code người thắng, và chỉ thu hồi phiên
    # sau khi đã khóa credential để phiên vừa mở cũng bị thu hồi.
    assert locked.enabled_at is None
    assert locked.secret_ciphertext is None
    assert locked.last_used_step is None
    assert stale.secret_ciphertext == "stale-secret"
    assert all(c.used_at is not None for c in codes)
    assert session.locked_reads
    assert session.advisory_locks
    assert session.events.index("credential_lock") < \
        session.events.index("revoke_update")
    assert session.commits == 1


def test_reset_first_create_race_loser_reuses_winner_row():
    actor, target = _actor(), _target()
    # Người thắng (enroll-start/reset kia) đã tạo dòng credential
    # và commit; bản chụp cũ của người thua chưa thấy dòng nào.
    locked = _cred(target, enabled_at=None,
                   secret_ciphertext=None,
                   pending_ciphertext="winner-pending")
    session = FakeSession(target, stale=None, locked=locked)
    svc = ManagerSecurityService(session)
    run(svc.reset_totp(actor, target.id, "mất máy"))
    # Không insert dòng thứ hai (PK user_id) thành 500; reset xóa
    # pending trên dòng người thắng như đường tuần tự.
    assert session.credentials_added == []
    assert locked.pending_ciphertext is None
    assert session.locked_reads
    assert session.advisory_locks
    assert session.commits == 1


def test_reset_normal_still_works():
    actor, target = _actor(), _target()
    locked = _cred(target)
    codes = [SimpleNamespace(used_at=None)]
    session = FakeSession(target, stale=locked, locked=locked,
                          codes=codes)
    svc = ManagerSecurityService(session)
    run(svc.reset_totp(actor, target.id, "mất máy"))
    assert locked.enabled_at is None
    assert locked.secret_ciphertext is None
    assert codes[0].used_at is not None
    assert session.commits == 1
