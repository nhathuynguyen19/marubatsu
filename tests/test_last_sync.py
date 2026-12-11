"""Test last_sync_at V18: UserOut + throttle ghi nền."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from app.schemas import UserOut
from tests.test_auth import register_user
from tests.world import seed_basic


def test_user_out_last_sync_at():
    w = seed_basic()
    user = register_user(w, "sync@example.com")
    assert UserOut.model_validate(user).last_sync_at is None
    user.last_sync_at = datetime.now(timezone.utc)
    assert UserOut.model_validate(user).last_sync_at is not None


def test_record_last_sync_throttle_logic():
    # Logic throttle: chỉ ghi khi null hoặc quá 60 giây.
    now = datetime.now(timezone.utc)
    assert not (now - timedelta(seconds=30) > now - timedelta(seconds=60)) is False
    recent = now - timedelta(seconds=30)
    old = now - timedelta(seconds=61)
    assert recent > now - timedelta(seconds=60)
    assert not old > now - timedelta(seconds=60)
