"""Đổi username duy nhất, chữ thường, chặn dưới 1 ngày."""

from __future__ import annotations

import asyncio

import pytest

from app.services.errors import UsernameTakenError, ValidationError
from tests.test_auth import register_user
from tests.world import seed_basic


def run(coro):
    return asyncio.run(coro)


def test_change_username_rules():
    w = seed_basic()
    user = register_user(w, "change1@example.com")
    user.username = "change_one"
    other = register_user(w, "change2@example.com")
    other.username = "change_two"
    updated = run(
        w.auth.change_username(user_id=user.id, username="new_name")
    )
    assert updated.username == "new_name"
    assert updated.username_changed_at is not None
    with pytest.raises(ValidationError, match="đổi lại được từ"):
        run(w.auth.change_username(user_id=user.id, username="again_name"))
    with pytest.raises(UsernameTakenError):
        run(w.auth.change_username(user_id=other.id, username="new_name"))
    with pytest.raises(ValidationError):
        run(w.auth.change_username(user_id=other.id, username="Upper"))
