"""Regression race trả lời/chuyển trạng thái góp ý.

Cùng lớp bug race #943-#962 (16/12/2026): Manager
``reply_feedback``/``update_feedback_status``/``withdraw_reply``
và ``FeedbackService.update_feedback`` (PATCH Manager/Admin) đọc
dòng góp ý không khóa rồi kiểm trạng thái/phản hồi trên bản chụp
cũ. Hai Manager song song cùng thấy chưa có phản hồi nên cả hai
cùng trả lời được: lượt sau ghi đè phản hồi người thắng, audit
hai lần — thay vì ``ConflictError`` như đường tuần tự. Chuyển
trạng thái cùng lớp: lượt thua ghi đè trạng thái người thắng.

Mô phỏng race không cần Postgres: đọc thường trả bản chụp cũ,
đọc có khóa (``with_for_update``) trả dòng người thắng đã commit.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services import manager as manager_mod
from app.services.errors import ConflictError, ValidationError
from app.services.feedback import DefaultFeedbackService
from app.services.manager import ManagerService
from tests.world import run

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def _actor(role="manager"):
    return SimpleNamespace(id=uuid.uuid4(), role=role, name="Giả")


def _row(row_id, **over):
    base = dict(
        id=row_id, user_id=None, type="bug", content="Góp ý giả",
        status="new", page=None, context_type=None, context_id=None,
        admin_reply=None, reply_author_id=None,
        reply_visibility=None, reply_updated_at=None,
        reply_withdrawn_at=None, created_at=NOW, updated_at=NOW)
    base.update(over)
    return SimpleNamespace(**base)


class FakeSession:
    """get thường trả bản chụp cũ; get có khóa trả người thắng."""

    def __init__(self, stale, winner):
        self.stale = stale
        self.winner = winner
        self.added = []
        self.commits = 0
        self.locked_reads = 0

    async def get(self, _model, row_id, with_for_update=False,
                  **_kw):
        if row_id != self.stale.id:
            return None
        if with_for_update:
            self.locked_reads += 1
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

    async def refresh(self, _row):
        pass


def _svc(session):
    manager_mod._rate = defaultdict(list)
    return ManagerService(session, content=None)


def test_reply_race_loser_conflicts():
    actor, winner_actor = _actor(), _actor()
    row_id = uuid.uuid4()
    stale = _row(row_id)
    winner = _row(
        row_id, status="in_progress", admin_reply="Người thắng",
        reply_author_id=winner_actor.id, reply_visibility="internal",
        reply_updated_at=NOW)
    session = FakeSession(stale, winner)
    with pytest.raises(ConflictError):
        run(_svc(session).reply_feedback(actor, row_id, "Người thua"))
    # Người thua không ghi đè/commit/audit, phản hồi giữ người thắng.
    assert session.commits == 0
    assert session.added == []
    assert winner.admin_reply == "Người thắng"
    assert session.locked_reads


def test_status_race_loser_rejected():
    actor = _actor()
    row_id = uuid.uuid4()
    stale = _row(row_id, status="new")
    winner = _row(row_id, status="closed")
    session = FakeSession(stale, winner)
    # new -> resolved hợp lệ trên bản chụp cũ, nhưng closed ->
    # resolved không hợp lệ trên dòng người thắng.
    with pytest.raises(ValidationError):
        run(_svc(session).update_feedback_status(
            actor, row_id, "resolved", "Lý do giả"))
    assert session.commits == 0
    assert session.added == []
    assert winner.status == "closed"
    assert session.locked_reads


def test_patch_manager_reply_race_loser_conflicts():
    actor, winner_actor = _actor(), _actor()
    row_id = uuid.uuid4()
    stale = _row(row_id)
    winner = _row(
        row_id, status="in_progress", admin_reply="Người thắng",
        reply_author_id=winner_actor.id, reply_visibility="internal",
        reply_updated_at=NOW)

    class FakeRepo:
        def __init__(self):
            self.updated = []

        async def get_by_id(self, _id, *, for_update=False, **_kw):
            return winner if for_update else stale

        async def update(self, row):
            self.updated.append(row)
            return row

    repo = FakeRepo()
    session = FakeSession(stale, winner)
    session.info = {}
    svc = DefaultFeedbackService(session, feedbacks=repo)
    manager_mod._rate = defaultdict(list)
    with pytest.raises(ConflictError):
        run(svc.update_feedback(
            row_id, admin_reply="Người thua", is_admin=True,
            actor_id=actor.id, actor_role="manager"))
    assert repo.updated == []
    assert winner.admin_reply == "Người thắng"


def test_reply_normal_still_works():
    actor = _actor()
    row_id = uuid.uuid4()
    row = _row(row_id)
    session = FakeSession(row, row)
    out = run(_svc(session).reply_feedback(actor, row_id, "Đã nhận"))
    assert out["admin_reply"] == "Đã nhận"
    assert out["status"] == "in_progress"
    assert session.commits == 1
    assert len(session.added) == 1  # audit
