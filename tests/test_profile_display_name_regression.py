"""Đổi tên hiển thị trong profile (Chủ tịch 10:22 13/12/2026).

Tên hiển thị = user.name: không duy nhất, không cooldown như
username, tối đa 100 ký tự, rỗng = xóa về NULL. Username giữ
nguyên. Frontend profile có mục riêng trước Tên đăng nhập.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.services.errors import ValidationError
from tests.test_auth import register_user
from tests.world import seed_basic

ROOT = Path(__file__).resolve().parents[1]


def run(coro):
    return asyncio.run(coro)


def test_change_display_name_rules():
    w = seed_basic()
    user = register_user(w, "display1@example.com")
    user.username = "display_one"
    other = register_user(w, "display2@example.com")
    other.username = "display_two"

    # Đặt tên + chuẩn hóa khoảng trắng, username không đổi.
    updated = run(
        w.auth.change_display_name(
            user_id=user.id, name="  Nguyễn   Văn  A "
        )
    )
    assert updated.name == "Nguyễn Văn A"
    assert updated.username == "display_one"

    # Không duy nhất: người khác dùng cùng tên hiển thị được.
    updated_other = run(
        w.auth.change_display_name(
            user_id=other.id, name="Nguyễn Văn A"
        )
    )
    assert updated_other.name == "Nguyễn Văn A"

    # Không cooldown: đổi liên tiếp ngay được.
    again = run(
        w.auth.change_display_name(user_id=user.id, name="Tên Mới")
    )
    assert again.name == "Tên Mới"

    # Rỗng = xóa về NULL.
    cleared = run(
        w.auth.change_display_name(user_id=user.id, name="   ")
    )
    assert cleared.name is None

    # Quá 100 ký tự bị chặn, tên cũ giữ nguyên.
    with pytest.raises(ValidationError, match="100"):
        run(
            w.auth.change_display_name(
                user_id=other.id, name="x" * 101
            )
        )
    assert other.name == "Nguyễn Văn A"


def test_profile_display_name_wiring():
    profile = (
        ROOT / "frontend/src/content/profile/index.html"
    ).read_text(encoding="utf-8")
    # Mục tên hiển thị đứng trước mục tên đăng nhập.
    assert profile.index('id="displayNameForm"') < profile.index(
        'id="usernameForm"'
    )
    for needle in (
        'id="profileDisplayName"',
        'id="newDisplayName"',
        'maxlength="100"',
        'id="displayNameBtn"',
        "/auth/me/display-name",
        "marubatsu-me",
    ):
        assert needle in profile, needle

    router = (ROOT / "app/routers/auth.py").read_text(
        encoding="utf-8"
    )
    assert '@router.patch("/me/display-name"' in router
    assert '@router.patch("/me/username"' in router
