"""Test cache user hiện tại TTL 30 giây — Giám đốc Backend duyệt.

Snapshot nhỏ không password_hash, không cache âm, giới hạn mục,
invalidate khi khóa/xóa/đổi role, require_admin kiểm tồn tại/khóa.
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

import pytest

from app.models import User
from app.services import user_cache
from app.services.auth import AccessClaims
from app.services.errors import AccountLockedError, AuthenticationError
from tests.test_auth import PASSWORD, register_user
from tests.world import run, seed_basic


@pytest.fixture(autouse=True)
def _clear_cache():
    user_cache.clear()
    yield
    user_cache.clear()


def _user(**kw):
    values = dict(
        id=uuid.uuid4(), email="a@example.com",
        password_hash="x" * 60, name="A", role="user",
        is_activated=True, is_deleted=False,
    )
    values.update(kw)
    return User(**values)


def _claims(user):
    now = datetime.now(timezone.utc)
    return AccessClaims(
        user_id=user.id, roles=[user.role],
        issued_at=now, expires_at=now,
    )


def test_snapshot_has_no_password_hash():
    user = _user()
    snapshot = user_cache.put(user)
    assert snapshot.password_hash == ""
    assert snapshot.email == user.email
    assert user_cache.get(user.id) is snapshot


def test_cache_ttl_expires(monkeypatch):
    user = _user()
    user_cache.put(user)
    real = time.monotonic
    monkeypatch.setattr(
        user_cache.time, "monotonic", lambda: real() + 31
    )
    assert user_cache.get(user.id) is None


def test_cache_limit_evicts_oldest(monkeypatch):
    monkeypatch.setattr(user_cache, "MAX_ENTRIES", 3)
    users = [_user(email=f"u{i}@example.com") for i in range(4)]
    for user in users:
        user_cache.put(user)
    assert user_cache.get(users[0].id) is None
    assert user_cache.get(users[3].id) is not None


def test_get_current_user_uses_cache_without_db():
    from app.routers import deps

    user = _user()
    user_cache.put(user)
    # session None: chạm DB sẽ lỗi, cache hit phải trả ngay.
    result = run(deps.get_current_user(_claims(user), session=None))
    assert result.id == user.id and result.password_hash == ""


def test_no_negative_cache_and_invalidate():
    user = _user()
    assert user_cache.get(user.id) is None
    user_cache.put(user)
    user_cache.invalidate(user.id)
    assert user_cache.get(user.id) is None


def test_lock_and_delete_invalidate_cache():
    w = seed_basic()
    admin = register_user(w, "admin@example.com")
    admin.role = "admin"
    run(w.users.update(admin))
    target = register_user(w, "target@example.com")
    user_cache.put(target)
    run(
        w.auth.set_user_activated(
            admin_id=admin.id, user_id=target.id, is_activated=False
        )
    )
    assert user_cache.get(target.id) is None
    user_cache.put(target)
    run(w.auth.delete_user_by_admin(admin_id=admin.id, user_id=target.id))
    assert user_cache.get(target.id) is None


def test_get_current_user_locked_not_cached(monkeypatch):
    from app.routers import deps

    admin = _user(role="admin", is_activated=False)

    class FakeRepo:
        def __init__(self, session):
            pass

        async def get_by_id(self, user_id):
            return admin

    monkeypatch.setattr(deps, "PostgresUserRepository", FakeRepo)
    with pytest.raises(AccountLockedError):
        run(deps.get_current_user(_claims(admin), session=None))
    assert user_cache.get(admin.id) is None  # không cache âm


def test_require_admin_checks_role_after_existence():
    from app.routers import deps
    from app.services.errors import ForbiddenError, StepUpRequiredError

    user = _user(role="user")
    with pytest.raises(ForbiddenError):
        run(deps.require_admin(_claims(user), user=user))
    # Manager cũng không qua cổng Admin; Admin đúng role DB nhưng
    # chưa step-up 2FA thì step_up_required, không nhận dữ liệu.
    manager = _user(role="manager")
    with pytest.raises(ForbiddenError):
        run(deps.require_admin(_claims(manager), user=manager))
    admin = _user(role="admin")
    with pytest.raises(StepUpRequiredError):
        run(deps.require_admin(_claims(admin), user=admin))
    # JWT admin nhưng role DB đã hạ manager -> 403 ngay.
    demoted = _user(role="manager")
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    claims = AccessClaims(
        user_id=demoted.id, roles=["admin"],
        issued_at=now, expires_at=now,
    )
    with pytest.raises(ForbiddenError):
        run(deps.require_admin(claims, user=demoted))
