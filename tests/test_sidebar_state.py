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


def test_sidebar_route_and_auth_me_contract():
    """Frontend goi PUT /study/states/sidebar + doc /auth/me
    sidebar_is_collapsed; route cu /study/sidebar khong con."""
    from app.routers.study import router
    from app.schemas import UserOut

    paths = {(r.path, tuple(sorted(r.methods or []))) for r in router.routes}
    assert ("/study/states/sidebar", ("GET",)) in paths
    assert ("/study/states/sidebar", ("PUT",)) in paths
    assert not any(p == "/study/sidebar" for p, _ in paths)
    assert UserOut.model_fields["sidebar_is_collapsed"].default is False
    layout = open("frontend/assets/layout.js", encoding="utf-8").read()
    assert "'/study/states/sidebar'" in layout
    assert "me.sidebar_is_collapsed" in layout


def test_kanji_lam_meaning_reverted_to_original():
    import json

    data = json.load(
        open("scripts/data/kanji-meaning-vi.json", encoding="utf-8")
    )
    assert data["檎"] == "lâm cầm"
