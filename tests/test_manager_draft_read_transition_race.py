"""Regression race expire/conflict khi đọc nháp Manager.

Cùng lớp bug race #943-#984 (16/12/2026): ``get_draft``/
``list_drafts`` gọi ``_expire_stale`` + ``_refresh_conflicts``
ghi trạng thái mục nháp trên bản chụp không khóa, trong khi
``review_item`` khóa dòng mục khi duyệt. Đọc nháp chạy đua
duyệt: lượt đọc thấy ``pending_review`` cũ, Admin duyệt áp
dụng xong commit, lượt đọc vẫn ghi đè mục
``approved_applied`` thành ``expired``/``conflict`` kèm
audit/thông báo/version lần hai — mục đã áp dụng bị hồi sinh
để gửi duyệt/áp dụng lại. Hai lượt đọc song song cũng
expire/conflict + audit/thông báo hai lần.

Mô phỏng race không cần Postgres: bản chụp qua ``scalar`` là
trạng thái cũ, còn đọc mục có khóa (``scalars`` + FOR UPDATE)
trả dòng người thắng đã commit.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.manager import ManagerService
from app.services.manager_content import snapshot_hash
from tests.world import run

NOW = datetime.now(timezone.utc)


def _item(item_id, status, *, updated_at, version=1):
    return SimpleNamespace(
        id=item_id, position=0, content_type="word",
        operation="update", target_id=str(uuid.uuid4()),
        payload={"meaning_vi": "nghĩa mới"},
        status=status, base_hash=snapshot_hash({"x": 1}),
        base_snapshot={"x": 1},
        depends_on_item_id=None, review_reason=None,
        reviewed_by_id=None, reviewed_at=None,
        applied_target_id=None, version=version,
        created_at=updated_at, updated_at=updated_at)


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
        else:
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


def _setup(*, stale_updated_at, winner_status, winner_updated_at,
           winner_version=3):
    owner = SimpleNamespace(
        id=uuid.uuid4(), role="manager", name="Manager giả",
        username="manager_gia", email="manager@example.test")
    item_id = uuid.uuid4()
    draft = SimpleNamespace(
        id=uuid.uuid4(), owner_id=owner.id, owner=owner,
        title="Nháp giả",
        items=[_item(item_id, "pending_review",
                     updated_at=stale_updated_at)],
        created_at=NOW, updated_at=NOW, submitted_at=None)
    winner = _item(item_id, winner_status,
                   updated_at=winner_updated_at,
                   version=winner_version)
    session = FakeSession(draft, [winner])

    async def snapshot(_content_type, _target_id):
        return {"x": 2}  # dữ liệu gốc đã đổi so với base_hash

    content = SimpleNamespace(
        warnings=lambda *a: [], snapshot=snapshot)
    return owner, draft, winner, session, ManagerService(
        session, content=content)


def test_read_expire_race_loser_does_not_unapprove():
    old = NOW - timedelta(days=40)
    owner, draft, winner, session, svc = _setup(
        stale_updated_at=old, winner_status="approved_applied",
        winner_updated_at=NOW)
    out = run(svc.get_draft(owner, draft.id))
    assert out["status"] == "approved_applied"
    assert draft.items[0].status == "approved_applied"
    assert draft.items[0].version == 3
    assert winner.status == "approved_applied"
    assert session.commits == 0
    assert session.added == []
    assert session.lock_stmts


def test_read_conflict_race_loser_does_not_unapprove():
    owner, draft, winner, session, svc = _setup(
        stale_updated_at=NOW, winner_status="approved_applied",
        winner_updated_at=NOW)
    out = run(svc.get_draft(owner, draft.id))
    assert out["status"] == "approved_applied"
    assert draft.items[0].status == "approved_applied"
    assert draft.items[0].version == 3
    assert winner.status == "approved_applied"
    assert session.commits == 0
    assert session.added == []
    assert session.lock_stmts


def test_read_expire_normal_still_works():
    old = NOW - timedelta(days=40)
    owner, draft, winner, session, svc = _setup(
        stale_updated_at=old, winner_status="pending_review",
        winner_updated_at=old, winner_version=1)
    out = run(svc.get_draft(owner, draft.id))
    assert out["status"] == "expired"
    assert draft.items[0].status == "expired"
    assert session.commits == 1
    assert len(session.added) == 2  # audit + thông báo
    assert session.lock_stmts
