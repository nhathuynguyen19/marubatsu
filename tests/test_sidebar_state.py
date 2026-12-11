"""Test API sidebar_is_collapsed V20."""

from __future__ import annotations

import asyncio

from app.routers.study import get_sidebar, save_sidebar
from app.schemas import SidebarStateIn
from tests.test_auth import register_user
from tests.world import seed_basic


def run(coro):
    return asyncio.run(coro)


def test_sidebar_write_read_default_open():
    w = seed_basic()
    user = register_user(w, "sidebar@example.com")
    assert run(get_sidebar(user, w.study_state)).sidebar_is_collapsed is False
    out = run(
        save_sidebar(
            SidebarStateIn(sidebar_is_collapsed=True),
            user,
            w.study_state,
        )
    )
    assert out.sidebar_is_collapsed is True
    assert run(get_sidebar(user, w.study_state)).sidebar_is_collapsed is True
