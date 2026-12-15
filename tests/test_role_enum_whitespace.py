"""Enum role Admin duong ghi chua strip.

#826 da strip enum feedback khi tao/cap nhat, nhung role Admin van
so nguyen van: create role=" admin " va set role=" user " bi
ValidationError du gia tri canonical hop le. Chuan hoa: strip truoc
kiem ROLES va luu canonical; toan khoang trang, hoa thuong, khoang
trang ben trong, gia tri sai that va None van ValidationError,
khong noi quyen.
"""

from __future__ import annotations

import pytest

from app.services.errors import ForbiddenError, ValidationError
from tests.test_admin_accounts import TEST_PASSWORD, _admin
from tests.world import World, run


def test_create_padded_admin_then_set_padded_user_exact_sequence():
    w = World()
    admin = _admin(w)
    created = run(
        w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="admin2@x.co",
            password=TEST_PASSWORD,
            role="  admin\t",
        )
    )
    assert created.role == "admin"

    demoted = run(
        w.auth.set_user_role(
            admin_id=admin.id, user_id=created.id, role="\nuser  "
        )
    )
    assert demoted.role == "user"
    promoted = run(
        w.auth.set_user_role(
            admin_id=admin.id, user_id=created.id, role=" admin "
        )
    )
    assert promoted.role == "admin"


def test_create_invalid_padded_role_still_rejected_without_row():
    w = World()
    admin = _admin(w)
    for index, raw in enumerate(("   ", " Admin ", "ad min", " guest ")):
        with pytest.raises(ValidationError):
            run(
                w.auth.create_user_by_admin(
                    admin_id=admin.id,
                    email=f"sai{index}@x.co",
                    password=TEST_PASSWORD,
                    role=raw,
                )
            )
        assert run(w.users.get_by_email(f"sai{index}@x.co")) is None


def test_set_invalid_padded_role_still_rejected_without_mutation():
    w = World()
    admin = _admin(w)
    created = run(
        w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="moi@x.co",
            password=TEST_PASSWORD,
            role="user",
        )
    )
    for raw in (None, "   ", " Admin ", "ad min", " guest "):
        with pytest.raises(ValidationError):
            run(
                w.auth.set_user_role(
                    admin_id=admin.id, user_id=created.id, role=raw
                )
            )
        assert created.role == "user"


def test_padded_user_role_still_hits_last_admin_guard():
    w = World()
    admin = _admin(w)
    other = run(
        w.auth.create_user_by_admin(
            admin_id=admin.id,
            email="admin2@x.co",
            password=TEST_PASSWORD,
            role="admin",
        )
    )
    # Ha admin con lai khi admin thuc hien tu ha chinh minh van bi chan
    # theo role canonical "user", khong lot qua nho khoang trang.
    with pytest.raises(ForbiddenError):
        run(
            w.auth.set_user_role(
                admin_id=admin.id, user_id=admin.id, role=" user "
            )
        )
    assert admin.role == "admin"
    assert other.role == "admin"
