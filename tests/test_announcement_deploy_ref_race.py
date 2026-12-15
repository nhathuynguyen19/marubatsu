"""Regression race nháp chuông deploy cùng deploy_ref.

Cùng lớp bug race IntegrityError #943-#954 (16/12/2026):
``create_deploy_draft`` kiểm ``deploy_ref`` trước (idempotent:
retry trả nháp cũ, không tính lượt ghi) rồi insert; unique index
một phần ``uq_announcements_deploy_ref`` là chốt cuối. Hai lượt
deploy/retry song song cùng ``deploy_ref`` cùng thấy trống thì
người thua ném IntegrityError thô -> 500, thay vì trả nháp người
thắng như đường kiểm trước.

Mô phỏng race không cần Postgres: kiểm trước thấy trống, tới
flush thì "người thắng" đã commit và ném IntegrityError đúng
constraint thật.
"""

from __future__ import annotations

import uuid
from collections import deque
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from app.services import announcements as ann_mod
from app.services.announcements import AnnouncementService
from tests.world import run

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)
DATA = {
    "category": "version",
    "title": "Tiêu đề giả",
    "body": "Nội dung giả",
    "version_label": "v-gia",
    "deploy_ref": "deploy-gia-race",
}


def _integrity_error():
    orig = Exception(
        "duplicate key value violates unique constraint "
        '"uq_announcements_deploy_ref"'
    )
    orig.constraint_name = "uq_announcements_deploy_ref"
    return IntegrityError(
        "INSERT INTO announcements (deploy_ref) VALUES ($1)",
        {},
        orig,
    )


def _actor():
    return SimpleNamespace(
        id=uuid.uuid4(), role="admin", name="Admin giả")


def _winner(actor):
    return SimpleNamespace(
        id=uuid.uuid4(), category="version", title="Tiêu đề giả",
        summary=None, body="Nội dung giả", version_label="v-gia",
        cta_path=None, published_at=None, revision=1,
        status="draft", source="deploy",
        deploy_ref="deploy-gia-race", created_by=actor.id,
        submitted_at=None, hidden_at=None, created_at=NOW,
        updated_at=NOW)


class FakeSession:
    """scalar theo hàng đợi; flush thua race nếu được dặn."""

    def __init__(self, actor, scalar_queue, *, flush_raises=False):
        self.actor = actor
        self.scalar_queue = deque(scalar_queue)
        self.flush_raises = flush_raises
        self.added = []
        self.commits = 0
        self.rollbacks = 0

    async def scalar(self, _stmt):
        return self.scalar_queue.popleft()

    async def get(self, _model, row_id):
        return self.actor if row_id == self.actor.id else None

    def add(self, row):
        self.added.append(row)

    async def flush(self):
        if self.flush_raises:
            raise _integrity_error()

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def _svc(actor, session):
    ann_mod._write_buckets[str(actor.id)] = deque()
    return AnnouncementService(session)


def test_deploy_draft_race_returns_winner():
    actor = _actor()
    winner = _winner(actor)
    session = FakeSession(actor, [None, winner], flush_raises=True)
    out = run(_svc(actor, session).create_deploy_draft(
        actor=actor, data=dict(DATA)))
    assert out["id"] == str(winner.id)
    assert out["deploy_ref"] == "deploy-gia-race"
    assert session.rollbacks == 1
    # Người thua không commit/audit thêm, lượt ghi chỉ tính 1 lần.
    assert session.commits == 0
    assert len(session.added) == 1
    assert len(ann_mod._write_buckets[str(actor.id)]) == 1


def test_deploy_draft_race_no_winner_reraises():
    actor = _actor()
    session = FakeSession(actor, [None, None], flush_raises=True)
    with pytest.raises(IntegrityError):
        run(_svc(actor, session).create_deploy_draft(
            actor=actor, data=dict(DATA)))
    assert session.rollbacks == 1
    assert session.commits == 0


def test_deploy_draft_normal_create_still_works():
    actor = _actor()
    session = FakeSession(actor, [None])
    out = run(_svc(actor, session).create_deploy_draft(
        actor=actor, data=dict(DATA)))
    assert out["deploy_ref"] == "deploy-gia-race"
    assert out["status"] == "draft"
    assert session.commits == 1
    assert session.rollbacks == 0
    # 1 dòng nháp + 1 dòng audit cùng transaction.
    assert len(session.added) == 2
