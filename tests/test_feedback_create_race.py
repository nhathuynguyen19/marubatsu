"""Regression race tạo góp ý trùng hệt / chạm trần giờ.

Cùng lớp bug race #943-#970 (16/12/2026): ``create_feedback`` đọc
danh sách góp ý gần đây không khóa rồi kiểm dedupe trùng hệt (đợt 3)
+ trần 10/giờ trên bản chụp cũ. Hai lượt song song cùng user gửi
trùng hệt đều thấy trống nên tạo hai dòng trùng; gửi khác nội dung
khi đã 9 dòng/giờ thì cả hai cùng qua trần 10. Khách trùng hệt:
kiểm dict trong bộ nhớ rồi mới ghi sau ``await add`` nên hai lượt
song song cùng client cũng tạo hai dòng.

Mô phỏng race không cần Postgres: khóa tạo góp ý chèn dòng người
thắng (người thắng commit trong lúc lượt thua chờ khóa); không khóa
thì danh sách đọc được vẫn là bản chụp cũ trống.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services.errors import ValidationError
from app.services.feedback import DefaultFeedbackService
from tests.world import run


class FakeSession:
    def __init__(self):
        self.info = {}
        self.commits = 0
        self.rollbacks = 0

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def flush(self):
        pass


def _row(user_id, content):
    return SimpleNamespace(
        id=uuid.uuid4(), user_id=user_id, type="bug",
        content=content, page=None, context_type=None,
        context_id=None, created_at=datetime.now(timezone.utc))


class StubFeedbacks:
    """Khóa tạo = chờ người thắng commit rồi mới đọc được dòng mới."""

    def __init__(self, rows=(), winner=None):
        self.rows = list(rows)
        self.winner = winner
        self.locks = 0
        self.added = []

    async def lock_create(self, user_id):
        self.locks += 1
        if self.winner is not None:
            self.rows.insert(0, self.winner)
            self.winner = None

    async def list_by_user(self, user_id, *, offset=0, limit=100):
        return [r for r in self.rows if r.user_id == user_id][:limit]

    async def add(self, row):
        self.added.append(row)
        row.id = uuid.uuid4()
        row.created_at = datetime.now(timezone.utc)
        self.rows.insert(0, row)
        return row


def _svc(feedbacks):
    return DefaultFeedbackService(FakeSession(), feedbacks=feedbacks)


def test_create_feedback_race_loser_returns_winner_duplicate():
    uid = uuid.uuid4()
    winner = _row(uid, "nút học bị đơ")
    feedbacks = StubFeedbacks(winner=winner)
    row = run(_svc(feedbacks).create_feedback(
        uid, type="bug", content="nút học bị đơ"))
    # Lượt thua trả dòng người thắng, không tạo dòng trùng thứ hai.
    assert row is winner
    assert feedbacks.added == []
    assert feedbacks.locks


def test_create_feedback_race_loser_hits_hourly_cap():
    uid = uuid.uuid4()
    rows = [_row(uid, f"góp ý {i}") for i in range(9)]
    winner = _row(uid, "góp ý người thắng")
    feedbacks = StubFeedbacks(rows, winner=winner)
    with pytest.raises(ValidationError):
        run(_svc(feedbacks).create_feedback(
            uid, type="bug", content="góp ý lượt thua"))
    assert feedbacks.added == []
    assert feedbacks.locks


def test_create_feedback_normal_still_works():
    uid = uuid.uuid4()
    feedbacks = StubFeedbacks()
    row = run(_svc(feedbacks).create_feedback(
        uid, type="bug", content="góp ý thường"))
    assert row.content == "góp ý thường"
    assert feedbacks.added == [row]
    assert feedbacks.locks


def test_create_feedback_guest_parallel_duplicate_blocked():
    # Lượt khách thứ hai chen vào đúng lúc lượt đầu đang await add:
    # dấu trùng phải ghi trước add thì lượt hai mới bị chặn.
    feedbacks = StubFeedbacks()
    svc = _svc(feedbacks)
    inner = {}

    async def reentrant_add(row):
        feedbacks.added.append(row)
        if inner:
            row.id = uuid.uuid4()
            row.created_at = datetime.now(timezone.utc)
            return row
        inner["entered"] = True
        try:
            await svc.create_feedback(
                None, type="bug", content="khách trùng hệt",
                client_key="client-race-test")
            inner["blocked"] = False
        except ValidationError:
            inner["blocked"] = True
        row.id = uuid.uuid4()
        row.created_at = datetime.now(timezone.utc)
        return row

    feedbacks.add = reentrant_add
    row = run(svc.create_feedback(
        None, type="bug", content="khách trùng hệt",
        client_key="client-race-test"))
    assert row.content == "khách trùng hệt"
    assert inner["blocked"] is True
    assert len(feedbacks.added) == 1
