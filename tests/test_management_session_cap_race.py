"""Regression race trần phiên quản lý khi mở song song.

Cùng lớp bug race #943-#974 (16/12/2026): ``_open_session``
insert phiên mới rồi truy vấn phiên cũ vượt trần
MAX_ACTIVE_SESSIONS trên bản chụp không khóa. Step-up TOTP được
tuần tự hóa bởi khóa credential, nhưng mở qua hai máy tin cậy
khác nhau (mỗi lượt chỉ khóa dòng device của mình) hoặc step-up
chạy đua máy tin cậy thì cả hai cùng thấy chưa vượt trần:
phiên thứ 11, 12... cùng sống, phá trần audit đợt 6 chống
phình bảng phiên. Tuần tự thì lượt sau thấy phiên người thắng
và thu hồi phiên cũ nhất.

Mô phỏng race không cần Postgres: truy vấn phiên cũ vượt trần
trả rỗng khi chưa lấy advisory lock theo user (bản chụp trước
khi người thắng commit), trả phiên cũ nhất sau khi đã khóa
(lượt thua chờ khóa, người thắng đã commit nên trần đã đầy).
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from app.models import User
from app.services.manager_security import ManagerSecurityService
from tests.world import run


def _user():
    return SimpleNamespace(
        id=uuid.uuid4(), role="manager", username="qa-gia",
        is_deleted=False, is_activated=True)


class FakeSession:
    def __init__(self, *, stale_id=None, user=None):
        self.stale_id = stale_id
        self.user = user
        self.locked = False
        self.lock_keys = []
        self.added = []
        self.updates = []
        self.info = {}

    async def get(self, model, _key, **_kw):
        # Khóa dòng user trước khi mở phiên (race thu hồi quyền).
        return self.user if model is User else None

    async def scalars(self, _stmt):
        # Chưa khóa theo user: bản chụp cũ chưa thấy phiên người
        # thắng nên tưởng chưa vượt trần.
        rows = [self.stale_id] if (
            self.locked and self.stale_id is not None) else []
        return SimpleNamespace(all=lambda: rows)

    async def execute(self, stmt):
        text = str(stmt)
        if "pg_advisory_xact_lock" in text:
            self.locked = True
            self.lock_keys.append(text)
            return SimpleNamespace(rowcount=1)
        self.updates.append(text)
        return SimpleNamespace(rowcount=1)

    def add(self, row):
        self.added.append(row)

    async def flush(self):
        pass


def test_parallel_open_loser_evicts_oldest_over_cap():
    user = _user()
    stale_id = uuid.uuid4()
    session = FakeSession(stale_id=stale_id, user=user)
    service = ManagerSecurityService(session)

    raw, row = run(service._open_session(user, via_trusted=True))

    assert raw
    assert row.user_id == user.id
    # Lượt thua phải khóa theo user trước khi đếm/thu hồi, thấy
    # phiên người thắng đã commit và thu hồi phiên cũ nhất.
    assert session.lock_keys
    assert str(user.id) in session.lock_keys[0]
    assert len(session.updates) == 1


def test_open_session_under_cap_no_eviction():
    user = _user()
    session = FakeSession(stale_id=None, user=user)
    service = ManagerSecurityService(session)

    raw, row = run(service._open_session(user, via_trusted=False))

    assert raw
    assert row.via_trusted_device is False
    assert session.lock_keys
    assert session.updates == []
