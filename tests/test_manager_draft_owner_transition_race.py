"""Regression race chuyển trạng thái nháp Manager phía chủ nháp.

Cùng lớp bug race #943-#961 (16/12/2026): ``update_draft`` và
``_owner_transition`` (submit/withdraw/cancel) đọc mục nháp không
khóa rồi kiểm trạng thái trên bản chụp cũ, trong khi
``review_item`` đã khóa dòng mục. Bấm đúp/hai máy song song:
submit thua race hủy vẫn hồi sinh mục ``cancelled`` thành
``pending_review``; withdraw thua race duyệt vẫn kéo mục
``approved_applied`` về ``draft`` để gửi duyệt/áp dụng lại;
audit/thông báo/version ghi hai lần.

Mô phỏng race không cần Postgres: bản chụp qua ``scalar`` là
trạng thái cũ, còn đọc mục có khóa (``scalars`` + FOR UPDATE)
trả dòng người thắng đã commit.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services.errors import ValidationError
from app.services.manager import ManagerService
from tests.world import run

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def _item(item_id, status, version=1):
    return SimpleNamespace(
        id=item_id, position=0, content_type="word",
        operation="create", target_id=None, payload={},
        status=status, base_hash=None, base_snapshot=None,
        depends_on_item_id=None, review_reason=None,
        reviewed_by_id=None, reviewed_at=None,
        applied_target_id=None, version=version,
        created_at=NOW, updated_at=NOW)


class FakeSession:
    """scalar trả nháp bản chụp cũ; scalars FOR UPDATE trả người thắng."""

    def __init__(self, draft, winner_items):
        self.draft = draft
        self.winner_items = winner_items
        self.added = []
        self.commits = 0
        self.lock_stmts = []
        self.info = {}

    async def scalar(self, _stmt):
        return self.draft

    async def scalars(self, stmt):
        if "FOR UPDATE" in str(stmt):
            self.lock_stmts.append(str(stmt))
            rows = self.winner_items
        else:  # admin_ids khi submit thành công
            rows = []
        return SimpleNamespace(all=lambda: rows)

    def add(self, row):
        self.added.append(row)

    async def flush(self):
        pass

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass


def _setup(stale_status, winner_status, winner_version=2):
    owner = SimpleNamespace(
        id=uuid.uuid4(), role="manager", name="Manager giả",
        username="manager_gia", email="manager@example.test")
    item_id = uuid.uuid4()
    draft = SimpleNamespace(
        id=uuid.uuid4(), owner_id=owner.id, owner=owner,
        title="Nháp giả", items=[_item(item_id, stale_status)],
        created_at=NOW, updated_at=NOW, submitted_at=None)
    winner = _item(item_id, winner_status, version=winner_version)
    session = FakeSession(draft, [winner])
    content = SimpleNamespace(warnings=lambda *a: [])
    return owner, draft, winner, session, ManagerService(
        session, content=content)


def test_submit_race_loser_does_not_resurrect_cancelled():
    owner, draft, winner, session, svc = _setup("draft", "cancelled")
    with pytest.raises(ValidationError):
        run(svc.submit_draft(owner, draft.id))
    assert session.commits == 0
    assert session.added == []
    assert winner.status == "cancelled"
    assert winner.version == 2
    assert session.lock_stmts


def test_withdraw_race_loser_does_not_unapprove():
    owner, draft, winner, session, svc = _setup(
        "pending_review", "approved_applied", winner_version=3)
    with pytest.raises(ValidationError):
        run(svc.withdraw_draft(owner, draft.id))
    assert session.commits == 0
    assert session.added == []
    assert winner.status == "approved_applied"
    assert winner.version == 3
    assert session.lock_stmts


def test_submit_normal_still_works():
    owner, draft, winner, session, svc = _setup("draft", "draft")
    out = run(svc.submit_draft(owner, draft.id))
    assert out["status"] == "pending_review"
    assert session.commits == 1
    assert draft.items[0].status == "pending_review"
    assert session.lock_stmts
