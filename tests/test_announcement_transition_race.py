"""Regression race chuyển trạng thái thông báo chuông.

Cùng lớp bug race #943-#959 (16/12/2026): ``transition`` (đăng/
ẩn/khôi phục/bỏ), ``submit`` và ``update`` đọc dòng thông báo
không khóa (``session.get``) rồi kiểm trạng thái/revision trên
bản chụp cũ. Hai Admin/bấm đúp song song cùng thấy ``draft`` nên
cả hai cùng đăng được: audit hai lần, revision nhảy 2,
``published_at`` bị ghi đè — thay vì người thua nhận
``ConflictError`` như đường tuần tự. ``update`` cùng lớp: hai
lượt sửa cùng revision đều qua kiểm, lượt sau ghi đè mất lượt
trước.

Mô phỏng race không cần Postgres: bản chụp qua ``get`` là trạng
thái cũ, còn đọc có khóa (``get`` + ``with_for_update``) trả dòng
người thắng đã commit.
"""

from __future__ import annotations

import uuid
from collections import deque
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services import announcements as ann_mod
from app.services.announcements import AnnouncementService
from app.services.errors import ConflictError
from tests.world import run

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def _actor():
    return SimpleNamespace(
        id=uuid.uuid4(), role="admin", name="Admin giả")


def _row(row_id, status, revision=1):
    return SimpleNamespace(
        id=row_id, category="feature", title="Tiêu đề giả",
        summary=None, body="Nội dung giả", version_label=None,
        cta_path=None, published_at=NOW if status == "published"
        else None, published_by=None, revision=revision,
        status=status, source="manual", deploy_ref=None,
        created_by=None, submitted_at=None, hidden_at=None,
        discarded_at=None, created_at=NOW, updated_at=NOW)


class FakeSession:
    """get trả bản chụp cũ; scalar (đọc có khóa) trả người thắng."""

    def __init__(self, actor, stale, winner):
        self.actor = actor
        self.stale = stale
        self.winner = winner
        self.added = []
        self.commits = 0
        self.scalar_stmts = []

    async def get(self, _model, row_id, with_for_update=False):
        if row_id == self.actor.id:
            return self.actor
        if with_for_update:
            self.scalar_stmts.append("FOR UPDATE")
            return self.winner
        return self.stale

    def add(self, row):
        self.added.append(row)

    async def flush(self):
        pass

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass


def _svc(actor, session):
    ann_mod._write_buckets[str(actor.id)] = deque()
    return AnnouncementService(session)


def test_publish_race_loser_conflicts():
    actor = _actor()
    row_id = uuid.uuid4()
    stale = _row(row_id, "draft")
    winner = _row(row_id, "published", revision=2)
    session = FakeSession(actor, stale, winner)
    with pytest.raises(ConflictError):
        run(_svc(actor, session).transition(
            actor=actor, announcement_id=row_id, action="publish"))
    # Người thua không commit/audit thêm, revision giữ của người thắng.
    assert session.commits == 0
    assert session.added == []
    assert winner.revision == 2
    assert session.scalar_stmts
    assert "FOR UPDATE" in session.scalar_stmts[0]


def test_hide_race_loser_conflicts():
    actor = _actor()
    row_id = uuid.uuid4()
    stale = _row(row_id, "published")
    winner = _row(row_id, "hidden", revision=2)
    session = FakeSession(actor, stale, winner)
    with pytest.raises(ConflictError):
        run(_svc(actor, session).transition(
            actor=actor, announcement_id=row_id, action="hide",
            reason="Lý do giả"))
    assert session.commits == 0
    assert session.added == []
    assert winner.revision == 2


def test_publish_normal_still_works():
    actor = _actor()
    row_id = uuid.uuid4()
    row = _row(row_id, "draft")
    session = FakeSession(actor, row, row)
    out = run(_svc(actor, session).transition(
        actor=actor, announcement_id=row_id, action="publish"))
    assert out["status"] == "published"
    assert row.revision == 2
    assert session.commits == 1
