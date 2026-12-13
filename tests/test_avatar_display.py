"""Regression: avatar_url hiện ở profile/header/ranking.

Lỗi 13/12: upload/lưu đúng nhưng profile ghi đè <img> bằng chữ cái
đầu, header luôn chữ cái đầu, ranking API/UI chưa nối avatar_url.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from tests.test_auth import register_user
from tests.world import seed_basic

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_profile_renders_avatar_img_not_overwrite_initial():
    src = _read("frontend/src/content/profile/index.html")
    # requireAuth phải nhánh avatar_url -> <img>, không gán textContent vô điều kiện
    assert "if (user.avatar_url)" in src
    assert "img.src = user.avatar_url" in src
    assert "document.getElementById('avatarBig').textContent =\n      (user.name" not in src
    # upload/delete đồng bộ marubatsu-me + invalidate + header
    assert "syncMeAvatar(url2)" in src
    assert "syncMeAvatar(null)" in src
    assert "marubatsu-me" in src and "invalidateMe" in src


def test_header_avatar_img_fallback_initial():
    src = _read("frontend/assets/auth.js")
    assert "user.avatar_url" in src
    assert "object-cover" in src
    assert "onerror" in src and "initialOf(user)" in src


def test_ranking_frontend_avatar_img_fallback():
    src = _read("frontend/src/content/ranking/index.html")
    assert "function avatarHtml(name, idx, size, avatarUrl)" in src
    assert "u.avatar_url" in src and "MY_RANK.avatar_url" in src
    assert "onerror" in src


def test_ranking_api_returns_avatar_url():
    w = seed_basic()
    an = register_user(w, "an.avatar@example.com")
    binh = register_user(w, "binh.avatar@example.com")
    an.username, an.name = "an.avatar", "An"
    an.avatar_url = "https://pub-x.r2.dev/avatars/u/2.jpg"
    binh.username, binh.name = "binh.avatar", "Binh"
    binh.avatar_url = None
    rows = asyncio.run(w.users.ranking())
    by_user = {r["username"]: r for r in rows}
    assert by_user["an.avatar"]["avatar_url"].endswith("/2.jpg")
    assert by_user["binh.avatar"]["avatar_url"] is None

    from app.schemas import RankingEntryOut

    entry = RankingEntryOut(
        rank=1, username="an.avatar", words=0, times=0,
        avatar_url=by_user["an.avatar"]["avatar_url"],
    )
    assert entry.avatar_url.endswith("/2.jpg")
    # router truyền avatar_url, repo select cột avatar_url
    assert 'avatar_url=row.get("avatar_url")' in _read("app/routers/ranking.py")
    assert "User.avatar_url" in _read("app/repositories/postgres/users.py")
