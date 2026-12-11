"""Refresh401: nhiều context cùng mã cũ đều xoay được trong grace."""

from __future__ import annotations

import asyncio

from tests.test_auth import login_ok, register_user
from tests.world import seed_basic


def run(coro):
    return asyncio.run(coro)


def test_same_old_refresh_token_multiple_contexts():
    w = seed_basic()
    register_user(w, "refresh401@example.com")
    first = login_ok(w, "refresh401@example.com")
    old = first.refresh_token
    assert old
    results = [
        run(w.auth.refresh(refresh_token=old)) for _ in range(4)
    ]
    assert all(r.access_token for r in results)
    assert len({r.refresh_token for r in results}) == 4
