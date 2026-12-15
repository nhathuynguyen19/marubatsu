"""Regression race bắt đầu bật 2FA (enroll-start) song song.

Cùng lớp bug race #943-#981 (16/12/2026): ``enroll_start`` đọc
credential không khóa (``_credential(create=True)``) rồi kiểm
``enabled_at`` trên bản chụp cũ, trong khi ``enroll_confirm`` đã
khóa dòng credential (#968). Hai lượt enroll-start đầu tiên song
song cùng thấy chưa có dòng nên cùng insert PK ``user_id`` —
người thua thành IntegrityError 500. Enroll-start chạy đua
enroll-confirm: lượt start đọc ``enabled_at`` trống, confirm
commit bật 2FA, start vẫn ghi ``pending`` lên credential đã bật
— confirm lại bằng secret mới phát lại recovery code, né đường
reset 2FA như đường tuần tự chặn.

Mô phỏng race không cần Postgres: đọc thường trả bản chụp cũ,
đọc có khóa trả trạng thái sau khi người thắng commit.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services.errors import ConflictError
from app.services.manager_security import ManagerSecurityService
from tests.world import run

NOW = datetime.now(timezone.utc)


def _user():
    return SimpleNamespace(
        id=uuid.uuid4(), role="manager", username="qa-gia",
        is_deleted=False)


def _cred(user, **over):
    base = dict(
        user_id=user.id, enabled_at=None,
        secret_ciphertext=None,
        pending_ciphertext=None, pending_expires_at=None,
        locked_until=None, failed_attempts=0, last_used_step=None)
    base.update(over)
    return SimpleNamespace(**base)


class FakeSession:
    """Đọc thường = bản chụp cũ; đọc có khóa = sau người thắng."""

    def __init__(self, stale, locked):
        self.stale = stale
        self.locked = locked
        self.locked_reads = 0
        self.advisory_locks = 0
        self.added = []
        self.commits = 0
        self.info = {}

    async def get(self, _model, _key, **kw):
        if kw.get("with_for_update"):
            self.locked_reads += 1
            return self.locked
        return self.stale

    async def execute(self, _stmt):
        # Advisory lock theo user tuần tự hóa lượt tạo đầu tiên.
        self.advisory_locks += 1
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
                if type(r).__name__ == "UserTotpCredential"]


def test_enroll_start_loser_vs_confirm_rejected():
    user = _user()
    stale = _cred(user)
    # Người thắng (enroll-confirm) đã bật 2FA và commit.
    locked = _cred(user, enabled_at=NOW, secret_ciphertext=b"x")
    session = FakeSession(stale, locked)
    svc = ManagerSecurityService(session)
    with pytest.raises(ConflictError):
        run(svc.enroll_start(user))
    # Không ghi pending lên credential đã bật, không audit/commit.
    assert locked.pending_ciphertext is None
    assert stale.pending_ciphertext is None
    assert session.added == []
    assert session.commits == 0
    assert session.locked_reads
    assert session.advisory_locks


def test_enroll_start_first_create_race_loser_reuses_winner_row():
    user = _user()
    # Người thắng đã tạo dòng credential + pending và commit;
    # bản chụp cũ của người thua chưa thấy dòng nào.
    locked = _cred(user, pending_ciphertext=b"winner",
                   pending_expires_at=NOW)
    session = FakeSession(stale=None, locked=locked)
    svc = ManagerSecurityService(session)
    out = run(svc.enroll_start(user))
    # Không insert dòng thứ hai (PK user_id) thành 500; lượt thua
    # xoay pending trên dòng người thắng như enroll-start tuần tự
    # lần hai, secret trả về là secret còn hiệu lực.
    assert out["secret"]
    assert session.credentials_added == []
    assert locked.pending_ciphertext not in (None, b"winner")
    assert session.commits == 1
    assert session.locked_reads
    assert session.advisory_locks


def test_enroll_start_normal_still_works():
    user = _user()
    locked = _cred(user)
    session = FakeSession(stale=locked, locked=locked)
    svc = ManagerSecurityService(session)
    out = run(svc.enroll_start(user))
    assert out["secret"]
    assert locked.pending_ciphertext
    assert session.commits == 1
