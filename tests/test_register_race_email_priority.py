"""Regression race đăng ký: ưu tiên lỗi trùng email trước username.

Exact-sequence (phát hiện 16/12/2026 khi rà
test_auth_register_race_same_email_real_db): hai đăng ký cùng lúc
cùng email, không truyền username nên username suy từ email cũng
trùng. Đường kiểm trước chốt email trước username, nhưng insert
thua race ném IntegrityError với constraint username
(uq_users_username_lower) — nhánh xử lý cũ soi substring
"username" trước nên trả UsernameTakenError thay EmailTakenError,
trái thứ tự đã chốt.

Test mô phỏng race không cần Postgres (CI chưa gắn pgserver):
kiểm trước thấy trống, tới add() thì "người thắng" đã commit
dòng trùng và add() ném IntegrityError đúng constraint thật.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import User
from app.services.errors import EmailTakenError, UsernameTakenError
from tests.world import run, seed_basic

PASSWORD = "MatKhauManh123!"


def _integrity_error(constraint: str) -> IntegrityError:
    orig = Exception(
        "duplicate key value violates unique constraint "
        f'"{constraint}"'
    )
    # asyncpg gắn constraint_name lên lỗi gốc; psycopg qua diag.
    orig.constraint_name = constraint  # type: ignore[attr-defined]
    return IntegrityError(
        "INSERT INTO users (email, username) VALUES ($1, $2)",
        {},
        orig,
    )


def _race_add(w, *, winner_email: str, winner_username: str,
              constraint: str):
    """add() thua race: người thắng commit trước, insert bị chặn."""
    async def add(entity):
        w.put(User(
            id=uuid.uuid4(),
            email=winner_email,
            username=winner_username,
            password_hash="x" * 60,
            role="user",
            is_deleted=False,
            is_activated=True,
            tour_seen=False,
        ))
        raise _integrity_error(constraint)

    w.users.add = add


def test_race_same_email_derived_username_reports_email_taken():
    w = seed_basic()
    # Cùng email + username suy ra cùng trùng; DB báo constraint
    # username trước — vẫn phải trả lỗi email (ưu tiên email).
    _race_add(
        w,
        winner_email="race@example.com",
        winner_username="race",
        constraint="uq_users_username_lower",
    )
    with pytest.raises(EmailTakenError):
        run(w.auth.register(
            email="race@example.com",
            password=PASSWORD,
            consent=True,
        ))


def test_race_same_username_other_email_reports_username_taken():
    w = seed_basic()
    _race_add(
        w,
        winner_email="winner@example.com",
        winner_username="raceuser",
        constraint="uq_users_username_lower",
    )
    with pytest.raises(UsernameTakenError):
        run(w.auth.register(
            email="loser@example.com",
            password=PASSWORD,
            username="raceuser",
            consent=True,
        ))


def test_race_email_constraint_reports_email_taken():
    w = seed_basic()
    _race_add(
        w,
        winner_email="race@example.com",
        winner_username="someoneelse",
        constraint="users_email_key",
    )
    with pytest.raises(EmailTakenError):
        run(w.auth.register(
            email="race@example.com",
            password=PASSWORD,
            username="losername",
            consent=True,
        ))
