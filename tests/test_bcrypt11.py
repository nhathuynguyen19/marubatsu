"""Bcrypt 11: hash mới cost 11, login nâng cấp hash cũ 12."""

from __future__ import annotations

import asyncio

import bcrypt

from app.services.auth import BCRYPT_ROUNDS, _hash_password
from tests.test_auth import PASSWORD, login_ok, register_user
from tests.world import seed_basic


def run(coro):
    return asyncio.run(coro)


def test_bcrypt11_and_rehash_on_login():
    assert BCRYPT_ROUNDS == 11
    assert _hash_password("password-123").startswith("$2b$11$")
    w = seed_basic()
    user = register_user(w, "bcrypt11@example.com")
    user.password_hash = bcrypt.hashpw(
        PASSWORD.encode(), bcrypt.gensalt(rounds=12)
    ).decode()
    assert user.password_hash.startswith("$2b$12$")
    login_ok(w, "bcrypt11@example.com")
    assert user.password_hash.startswith("$2b$12$")  # không rehash xuống
