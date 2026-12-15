"""Regression race Admin tạo tài khoản: thua race không thành 500.

Tồn dư ghi nhận khi sửa bug race đăng ký #943 (16/12/2026):
``create_user_by_admin`` kiểm trùng email/username trước rồi
``add()`` mà không bọc ``IntegrityError``. Hai Admin tạo cùng lúc,
hoặc Admin tạo trùng với một đăng ký công khai đang chạy, thì
insert thua race ném IntegrityError thô -> 500, thay vì lỗi trùng
rõ như đường kiểm trước (email: ValidationError "Email này đã có
tài khoản."; username: UsernameTakenError). Cả email lẫn username
cùng trùng thì ưu tiên lỗi email như thứ tự kiểm trước.

Test mô phỏng race không cần Postgres (CI chưa gắn pgserver):
kiểm trước thấy trống, tới add() thì "người thắng" đã commit dòng
trùng và add() ném IntegrityError đúng constraint thật.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import User
from app.services.errors import UsernameTakenError, ValidationError
from tests.world import World, run

PASSWORD = "MatKhauManh123!"


def _admin(w: World) -> User:
    result = run(w.auth.register(
        email="admin@x.co", password=PASSWORD, consent=True,
    ))
    admin = run(w.users.get_by_id(result.user_id))
    assert admin is not None
    admin.role = "admin"
    return admin


def _integrity_error(constraint: str) -> IntegrityError:
    orig = Exception(
        "duplicate key value violates unique constraint "
        f'"{constraint}"'
    )
    orig.constraint_name = constraint  # type: ignore[attr-defined]
    return IntegrityError(
        "INSERT INTO users (email, username) VALUES ($1, $2)",
        {},
        orig,
    )


def _race_add(w, *, winner_email, winner_username, constraint):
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


def test_admin_create_race_same_email_reports_email_taken():
    w = World()
    admin = _admin(w)
    # Cùng email + username suy ra cùng trùng; DB báo constraint
    # username trước — vẫn ưu tiên lỗi email như kiểm trước.
    _race_add(
        w,
        winner_email="race@x.co",
        winner_username="race",
        constraint="uq_users_username_lower",
    )
    with pytest.raises(
        ValidationError, match="Email này đã có tài khoản"
    ):
        run(w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="race@x.co",
            password=PASSWORD,
        ))


def test_admin_create_race_same_username_reports_username_taken():
    w = World()
    admin = _admin(w)
    _race_add(
        w,
        winner_email="winner@x.co",
        winner_username="raceuser",
        constraint="uq_users_username_lower",
    )
    with pytest.raises(UsernameTakenError):
        run(w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="loser@x.co",
            password=PASSWORD,
            username="raceuser",
        ))


def test_admin_create_race_email_constraint_reports_email_taken():
    w = World()
    admin = _admin(w)
    _race_add(
        w,
        winner_email="race@x.co",
        winner_username="someoneelse",
        constraint="users_email_key",
    )
    with pytest.raises(
        ValidationError, match="Email này đã có tài khoản"
    ):
        run(w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="race@x.co",
            password=PASSWORD,
            username="losername",
        ))
