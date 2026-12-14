"""Không lộ email làm danh tính dự phòng (PR #157 port, 14/12/2026).

Avatar title/chữ cái đầu và đầu hồ sơ: có tên hiển thị thì hiện tên,
không thì @username, không bao giờ fallback email (email chỉ hiện ở
dòng Email riêng trong hồ sơ của chính người dùng).
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _fn(src: str, name: str) -> str:
    body = src[src.index(f"function {name}"):]
    return body[: body.index("\n  }")]


def test_avatar_title_and_initial_never_fallback_email():
    auth = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")
    initial = _fn(auth, "initialOf")
    assert "user.username" in initial
    assert "email" not in initial
    # title nút avatar: tên hoặc @username, không email.
    title_line = next(
        line for line in auth.splitlines() if "avatarBtn" in line and "title=" in line
    ) if "title=" in auth else ""
    area = auth[auth.index('id="avatarBtn"') - 400: auth.index('id="avatarBtn"') + 200]
    assert "'@' + user.username" in area
    assert "user.email" not in area


def test_profile_head_never_fallback_email():
    profile = (
        ROOT / "frontend/src/content/profile/index.html"
    ).read_text(encoding="utf-8")
    head_name = _fn(profile, "headName")
    head_initial = _fn(profile, "headInitial")
    assert "'@' + u.username" in head_name
    assert "email" not in head_name
    assert "u.username" in head_initial
    assert "email" not in head_initial
    # Dòng Email riêng trong hồ sơ chính chủ vẫn giữ.
    assert "profileEmail').textContent = me.email" in profile
