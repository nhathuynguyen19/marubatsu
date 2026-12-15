"""Regression race né khóa đăng nhập/đổi mật khẩu song song.

Cùng lớp bug race #943-#976 (16/12/2026), tồn dư audit đợt 2:
``login``/``change_password`` kiểm ``is_locked`` rồi mới ``await``
kiểm mật khẩu (bcrypt xếp hàng semaphore). Một loạt lượt song song
cùng định danh đều qua kiểm khóa trước khi lần sai nào được ghi,
nên dò được nhiều hơn 5 mật khẩu trong một loạt thay vì bị khóa
15 phút như đường tuần tự (change_password khóa dòng user nhưng
kiểm khóa nằm ngoài khóa dòng nên lượt xếp hàng vẫn lọt).
"""

from __future__ import annotations

import asyncio

from app.services.errors import AccountLockedError, AuthenticationError
from tests.world import World, run, utc

PASSWORD = "MatKhau123!"


def _register(w: World, email: str):
    res = run(
        w.auth.register(
            email=email, password=PASSWORD, name="Test", consent=True
        )
    )
    user = run(w.users.get_by_id(res.user_id))
    run(w.auth.verify_email(token=w.mailer.sent[-1].token))
    return user


def test_parallel_wrong_logins_still_lock_after_five():
    w = World()
    _register(w, "song-song@x.co")
    t0 = utc(2026, 12, 16)

    async def burst():
        return await asyncio.gather(
            *(
                w.auth.login(
                    email="song-song@x.co",
                    password=f"Sai{i}MatKhau!",
                    now=t0,
                )
                for i in range(12)
            ),
            return_exceptions=True,
        )

    results = run(burst())
    wrong = [r for r in results if isinstance(r, AuthenticationError)
             and not isinstance(r, AccountLockedError)]
    locked = [r for r in results if isinstance(r, AccountLockedError)]
    # Tuần tự: đúng 5 lần sai được kiểm, từ lần 6 bị khóa.
    assert len(wrong) == 5, results
    assert len(locked) == 7, results


def test_parallel_wrong_change_password_still_lock_after_five():
    w = World()
    user = _register(w, "doi-song-song@x.co")
    t0 = utc(2026, 12, 16)

    async def burst():
        return await asyncio.gather(
            *(
                w.auth.change_password(
                    user_id=user.id,
                    current_password=f"Sai{i}MatKhau!",
                    new_password="MatKhauMoi123!",
                    now=t0,
                )
                for i in range(12)
            ),
            return_exceptions=True,
        )

    results = run(burst())
    wrong = [r for r in results if isinstance(r, AuthenticationError)
             and not isinstance(r, AccountLockedError)]
    locked = [r for r in results if isinstance(r, AccountLockedError)]
    assert len(wrong) == 5, results
    assert len(locked) == 7, results


def test_correct_login_still_works_after_parallel_burst_other_user():
    w = World()
    _register(w, "dung@x.co")
    _register(w, "khac@x.co")
    t0 = utc(2026, 12, 16)

    async def burst():
        return await asyncio.gather(
            w.auth.login(email="dung@x.co", password=PASSWORD, now=t0),
            w.auth.login(email="khac@x.co", password=PASSWORD, now=t0),
        )

    first, second = run(burst())
    assert first.access_token and second.access_token
