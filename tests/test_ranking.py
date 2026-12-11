"""Test xếp hạng tiến độ thật, bỏ mẫu."""

from __future__ import annotations

import asyncio

from tests.test_auth import register_user
from tests.world import seed_basic


def run(coro):
    return asyncio.run(coro)


def _progress(w, user, word, mastery, reps):
    from app.models import LearningProgress

    import uuid

    row = LearningProgress(
        id=uuid.uuid4(),
        user_id=user.id,
        word_id=word.id,
        mastery_level=mastery,
        reps=reps,
    )
    w.store.table(LearningProgress)[row.id] = row
    return row


def test_ranking_real_progress_username_name():
    w = seed_basic()
    an = register_user(w, "an@example.com")
    binh = register_user(w, "binh@example.com")
    an.username, an.name = "an.tran", "An"
    binh.username, binh.name = "binh.ngo", None
    _progress(w, an, w.w_akarui, "known", 5)
    _progress(w, an, w.w_takai, "half", 3)
    _progress(w, binh, w.w_akarui, "known", 2)
    rows = run(w.users.ranking())
    assert [(r["username"], r["words"], r["times"]) for r in rows] == [
        ("an.tran", 1, 8),
        ("binh.ngo", 1, 2),
    ]
    assert rows[0]["name"] == "An"
    assert rows[1]["name"] is None
