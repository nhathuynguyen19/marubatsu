"""Regression race slug kiến thức nền: thua race không thành 500.

Cùng lớp bug race IntegrityError #943-#950 (16/12/2026):
``create_foundation`` kiểm dedupe/slug trước rồi ``add()`` không bọc
``IntegrityError``; slug có unique index một phần
``uq_grammar_foundations_slug``. Hai Admin/bấm đúp cùng tạo một slug
thì insert thua race ném IntegrityError thô -> 500, thay vì kết quả
đường kiểm trước: trùng hệt trả dòng cũ idempotent (audit đợt 7),
slug trùng nội dung khác ``ValidationError``. Sửa slug sang slug
người khác vừa lấy cũng vậy.

Mô phỏng race không cần Postgres: kiểm trước thấy trống, tới
add()/update() thì "người thắng" đã commit và ném IntegrityError
đúng constraint thật.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import GrammarFoundation
from app.services.errors import ValidationError
from tests.world import run, seed_basic

BODY = {
    "topic": "nhóm động từ",
    "content": "nội dung",
    "example": "食べる",
    "slug": "nhom-dong-tu",
}


def _integrity_error():
    orig = Exception(
        "duplicate key value violates unique constraint "
        '"uq_grammar_foundations_slug"'
    )
    orig.constraint_name = "uq_grammar_foundations_slug"
    return IntegrityError(
        "INSERT INTO grammar_foundations (slug) VALUES ($1)",
        {},
        orig,
    )


def _winner(**kw):
    fields = {
        "topic": BODY["topic"],
        "content": BODY["content"],
        "example": BODY["example"],
        "group_name": BODY["topic"],
        "slug": BODY["slug"],
        "summary": None,
        "tags": [],
        "level": None,
        "sort_order": 0,
        "search_keywords": None,
    }
    fields.update(kw)
    return GrammarFoundation(
        id=uuid.uuid4(),
        is_deleted=False,
        edited_at=datetime.now(timezone.utc),
        **fields,
    )


def _race_add(w, winner):
    calls = {"n": 0}

    async def add(entity):
        calls["n"] += 1
        w.put(winner)
        raise _integrity_error()

    w.foundations.add = add
    return calls


def test_create_foundation_exact_race_returns_winner():
    w = seed_basic()
    winner = _winner()
    calls = _race_add(w, winner)
    row = run(w.catalog.create_foundation(is_admin=True, **BODY))
    assert row.id == winner.id
    assert calls["n"] == 1
    items, total = run(w.catalog.list_foundations(limit=10000))
    assert total == 1


def test_create_foundation_slug_race_other_content_validation():
    w = seed_basic()
    winner = _winner(content="nội dung người thắng")
    _race_add(w, winner)
    with pytest.raises(ValidationError):
        run(w.catalog.create_foundation(is_admin=True, **BODY))


def test_update_foundation_slug_race_validation():
    w = seed_basic()
    mine = w.foundation()
    winner = _winner()
    orig_update = w.foundations.update
    calls = {"n": 0}

    async def update(entity):
        calls["n"] += 1
        if calls["n"] == 1:
            w.put(winner)
            raise _integrity_error()
        return await orig_update(entity)

    w.foundations.update = update
    with pytest.raises(ValidationError):
        run(
            w.catalog.update_foundation(
                foundation_id=mine.id,
                is_admin=True,
                slug=BODY["slug"],
            )
        )
