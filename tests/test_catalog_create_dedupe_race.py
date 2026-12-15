"""Regression race tạo trùng hệt ngữ pháp/kiến thức nền.

Audit đợt 7: tạo trùng hệt mọi trường lõi trả dòng cũ idempotent
(double-click/retry/approve lại), nhưng dedupe chỉ quét bản chụp
không khóa rồi mới insert và không có unique chốt cho nội dung
trùng hệt (slug kiến thức nền có unique, kiến thức nền không slug
thì không; điểm ngữ pháp không unique nội dung). Hai Admin/bấm đúp
song song cùng một nội dung đều thấy trống nên tạo hai dòng trùng
+ audit/cache churn hai lần, phá idempotent đợt 7 (cùng lớp race
tạo góp ý #972).

Mô phỏng race không cần Postgres: ``lock_create`` là điểm lượt thua
phải chờ người thắng commit; người thắng chen vào đúng lúc lấy
khóa, sau đó dedupe phải thấy dòng người thắng và trả idempotent,
không insert dòng thứ hai.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.models import GrammarFoundation, GrammarPoint
from tests.world import run, seed_basic


def _grammar_body(w):
    return {
        "lesson_id": w.lesson_a1_l1.id,
        "title": "〜たい",
        "pattern": "Vたい",
        "usage": "muốn làm",
        "examples": [],
    }


def _grammar_winner(w, body):
    return GrammarPoint(
        id=f"g-{uuid.uuid4()}",
        lesson_id=body["lesson_id"],
        course_id=w.lesson_a1_l1.course_id,
        title=body["title"],
        pattern=body["pattern"],
        usage=body["usage"],
        examples=[],
        is_deleted=False,
        edited_at=datetime.now(timezone.utc),
    )


def test_grammar_create_exact_race_returns_winner():
    w = seed_basic()
    body = _grammar_body(w)
    winner = _grammar_winner(w, body)
    adds = {"n": 0}
    orig_add = w.grammar_points.add

    async def lock_create(key):
        # Lượt thua chờ khóa: người thắng commit trong lúc chờ.
        w.put(winner)

    async def add(entity):
        adds["n"] += 1
        return await orig_add(entity)

    w.grammar_points.lock_create = lock_create
    w.grammar_points.add = add
    row = run(w.catalog.create_grammar_point(**body))
    assert row.id == winner.id
    assert adds["n"] == 0
    rows = run(
        w.catalog.list_grammar_in_lesson(
            body["lesson_id"], limit=10000
        )
    )
    assert [r.id for r in rows].count(winner.id) == 1


def test_grammar_create_normal_still_creates():
    w = seed_basic()
    body = _grammar_body(w)
    row = run(w.catalog.create_grammar_point(**body))
    assert row.title == body["title"]
    again = run(w.catalog.create_grammar_point(**body))
    assert again.id == row.id


def test_foundation_create_exact_race_no_slug_returns_winner():
    w = seed_basic()
    body = {
        "topic": "nhóm động từ",
        "content": "nội dung",
        "example": "食べる",
    }
    winner = GrammarFoundation(
        id=uuid.uuid4(),
        topic=body["topic"],
        content=body["content"],
        example=body["example"],
        group_name=body["topic"],
        slug=None,
        summary=None,
        tags=[],
        level=None,
        sort_order=0,
        search_keywords=None,
        is_deleted=False,
        edited_at=datetime.now(timezone.utc),
    )
    adds = {"n": 0}
    orig_add = w.foundations.add

    async def lock_create(key):
        w.put(winner)

    async def add(entity):
        adds["n"] += 1
        return await orig_add(entity)

    w.foundations.lock_create = lock_create
    w.foundations.add = add
    row = run(w.catalog.create_foundation(is_admin=True, **body))
    assert row.id == winner.id
    assert adds["n"] == 0
    _items, total = run(w.catalog.list_foundations(limit=10000))
    assert total == 1


def test_foundation_create_normal_still_creates():
    w = seed_basic()
    body = {"topic": "nhóm động từ", "content": "nội dung"}
    row = run(w.catalog.create_foundation(is_admin=True, **body))
    assert row.topic == body["topic"]
    again = run(w.catalog.create_foundation(is_admin=True, **body))
    assert again.id == row.id
