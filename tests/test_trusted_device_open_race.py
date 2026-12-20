"""Regression race mở phiên bằng token máy tin cậy song song.

Cùng lớp bug race #943-#972 (16/12/2026): ``open_via_trusted``
đọc dòng TrustedDevice không khóa rồi kiểm token/trạng thái trên
bản chụp cũ. Hai lượt song song cùng một token (bấm đúp, hai tab,
hoặc kẻ sao chép token chạy đua chính chủ) đều thấy token còn
hiệu lực nên cả hai cùng xoay token + mở phiên quản lý: chuỗi
xoay token bị ghi đè (một token mới phát ra thành vô hiệu),
phát hiện dùng lại không kích hoạt. Tuần tự thì lượt hai chỉ
thấy ``previous_token_hash`` trong cửa sổ chuyển đổi và nhận
StepUpRequired "thử lại". Tương tự, hai lượt dùng lại token cũ
ngoài cửa sổ cùng lúc đều thu hồi + audit + thông báo hai lần.

Mô phỏng race không cần Postgres: đọc thường trả bản chụp cũ,
đọc có khóa (FOR UPDATE) trả trạng thái sau khi người thắng
commit (Postgres READ COMMITTED đánh giá lại điều kiện token
sau khi chờ khóa: token đã xoay thì dòng không còn khớp).
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.models import User
from app.services.errors import StepUpRequiredError
from app.services.manager_security import ManagerSecurityService
from tests.world import run


def _now():
    # Fresh clock per test: module-level NOW goes stale during full
    # discovery collection, expiring the 30s transition window before
    # the test runs and turning the race loser into the reuse path
    # (A116). Production code reads the real clock at call time.
    return datetime.now(timezone.utc)


RAW = "trusted-token-gia"


def _digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _user():
    return SimpleNamespace(
        id=uuid.uuid4(), role="manager", username="qa-gia",
        is_deleted=False, is_activated=True)


def _device(user, **over):
    base = dict(
        id=uuid.uuid4(), user_id=user.id,
        token_hash=_digest(RAW), previous_token_hash=None,
        previous_valid_until=None, revoked_at=None,
        revoke_reason=None, role_at_grant="manager",
        last_used_at=None)
    base.update(over)
    return SimpleNamespace(**base)


class FakeSession:
    """scalar: đọc thường = bản chụp cũ; FOR UPDATE = sau thắng."""

    def __init__(self, *, current_stale=None, current_locked=None,
                 previous_stale=None, previous_locked=None,
                 user=None):
        self.user = user
        self.current_stale = current_stale
        self.current_locked = current_locked
        self.previous_stale = previous_stale
        self.previous_locked = previous_locked
        self.locked_reads = 0
        self.added = []
        self.commits = 0
        self.executes = 0
        self.info = {}

    async def get(self, model, _key, **_kw):
        # Khóa dòng user trước device (race thu hồi quyền).
        return self.user if model is User else None

    async def scalar(self, stmt):
        locked = getattr(stmt, "_for_update_arg", None) is not None
        if locked:
            self.locked_reads += 1
        if "previous_token_hash" in str(stmt.whereclause):
            return self.previous_locked if locked \
                else self.previous_stale
        return self.current_locked if locked else self.current_stale

    async def scalars(self, _stmt):
        return SimpleNamespace(all=lambda: [])

    async def execute(self, _stmt):
        self.executes += 1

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


def test_trusted_open_race_loser_retries_not_second_session():
    user = _user()
    stale = _device(user)
    # Người thắng đã xoay token và commit: tra token hiện tại có
    # khóa không còn khớp, token gửi lên nằm ở previous trong
    # cửa sổ chuyển đổi.
    winner = _device(
        user, id=stale.id, token_hash=_digest("token-moi-nguoi-thang"),
        previous_token_hash=_digest(RAW),
        previous_valid_until=_now() + timedelta(seconds=30))
    session = FakeSession(
        current_stale=stale, current_locked=None,
        previous_stale=winner, previous_locked=winner, user=user)
    svc = ManagerSecurityService(session)
    with pytest.raises(StepUpRequiredError):
        run(svc.open_via_trusted(user, RAW))
    # Người thua không mở phiên thứ hai, không xoay lại token,
    # không thu hồi/audit.
    assert session.sessions_opened == []
    assert stale.token_hash == _digest(RAW)
    assert session.commits == 0
    assert session.executes == 0
    assert session.locked_reads


def test_trusted_reuse_race_loser_no_double_revoke():
    user = _user()
    # Token cũ ngoài cửa sổ chuyển đổi: người thắng đã thu hồi
    # toàn bộ + audit + thông báo và commit.
    stale = _device(
        user, token_hash=_digest("token-moi"),
        previous_token_hash=_digest(RAW),
        previous_valid_until=_now() - timedelta(seconds=60))
    winner = _device(
        user, id=stale.id, token_hash=_digest("token-moi"),
        previous_token_hash=_digest(RAW),
        previous_valid_until=_now() - timedelta(seconds=60),
        revoked_at=_now(), revoke_reason="trusted_token_reuse")
    session = FakeSession(
        current_stale=None, current_locked=None,
        previous_stale=stale, previous_locked=winner, user=user)
    svc = ManagerSecurityService(session)
    with pytest.raises(StepUpRequiredError):
        run(svc.open_via_trusted(user, RAW))
    # Người thua không thu hồi/audit/thông báo lần hai.
    assert session.sessions_opened == []
    assert session.commits == 0
    assert session.executes == 0
    assert session.added == []
    assert session.locked_reads


def test_trusted_open_normal_still_rotates_and_opens():
    user = _user()
    device = _device(user)
    session = FakeSession(
        current_stale=device, current_locked=device, user=user)
    svc = ManagerSecurityService(session)
    result = run(svc.open_via_trusted(user, RAW))
    assert result["session_token"]
    assert result["trusted_token"]
    assert result["trusted_token"] != RAW
    assert device.previous_token_hash == _digest(RAW)
    assert device.token_hash == _digest(result["trusted_token"])
    assert len(session.sessions_opened) == 1
    assert session.commits == 1
