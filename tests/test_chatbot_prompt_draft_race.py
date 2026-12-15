"""Regression race lưu nháp system prompt trùng nội dung.

Cùng lớp bug race #943-#958 (16/12/2026): ``create_draft`` kiểm
nháp trùng hệt nội dung (đợt 3: retry trả bản cũ, không tạo
dòng/audit mới) TRƯỚC advisory lock. Hai Admin/bấm đúp cùng lưu
một nội dung: cả hai cùng thấy trống, lock chỉ tuần tự hóa
``version_no`` nên người thua vẫn insert nháp trùng thứ hai kèm
audit, phá idempotent đợt 3. Kiểm lại trùng sau khi lấy lock thì
người thua trả đúng nháp người thắng.

Mô phỏng race không cần Postgres: kiểm trước thấy trống, tới
lượt lấy lock thì "người thắng" đã commit nháp cùng nội dung.
"""

from __future__ import annotations

import uuid
from collections import deque
from types import SimpleNamespace

from app.services import chatbot_prompt as prompt_mod
from tests.world import run

CONTENT = "PROMPT GIA RACE " * 4


class FakeSession:
    """scalar phân biệt truy vấn max(version_no) với kiểm trùng."""

    def __init__(self, dedupe_queue):
        self.dedupe_queue = deque(dedupe_queue)
        self.added = []
        self.commits = 0
        self.rollbacks = 0
        self.locked = False

    async def scalar(self, stmt):
        if "max(chatbot_prompt_versions.version_no)" in str(stmt):
            return 5
        return self.dedupe_queue.popleft()

    async def execute(self, stmt):
        if "pg_advisory_xact_lock" in str(stmt):
            self.locked = True
        return SimpleNamespace()

    def add(self, row):
        self.added.append(row)

    async def flush(self):
        pass

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, row):
        pass


def _winner():
    return SimpleNamespace(
        id=uuid.uuid4(), version_no=6, status="draft")


def _create(session):
    return run(prompt_mod.create_draft(
        session, content=CONTENT, label=None, note=None,
        actor_id=uuid.uuid4(), ip=None))


def test_draft_race_returns_winner_without_duplicate():
    winner = _winner()
    # Kiểm trước trống; người thắng commit trong lúc chờ lock.
    session = FakeSession([None, winner])
    row = _create(session)
    assert row is winner
    assert session.added == []
    assert session.commits == 0


def test_draft_normal_create_still_inserts_and_commits():
    session = FakeSession([None, None])
    row = _create(session)
    assert row.version_no == 6
    assert row.status == "draft"
    # Nháp + audit cùng transaction.
    assert len(session.added) == 2
    assert session.commits == 1


def test_activate_race_second_click_is_noop():
    # Bấm đúp kích hoạt cùng bản: lượt thua chờ lock, khi vào
    # được thì bản đã active — phải no-op như kiểm trước, không
    # audit/tính lượt lần hai.
    row = SimpleNamespace(
        id=uuid.uuid4(), version_no=6, status="draft",
        is_default=False, content_sha256="x" * 64,
        prompt_content=CONTENT, activated_by=None,
        activated_at=None)
    session = FakeSession([])

    async def refresh(r):
        r.status = "active"

    session.refresh = refresh
    out = run(prompt_mod._activate_row(
        session, row, actor_id=uuid.uuid4(),
        action="chatbot_prompt.activate", ip=None))
    assert out is row
    assert session.added == []
    assert session.commits == 0


def test_draft_existing_returned_before_lock():
    winner = _winner()
    session = FakeSession([winner])
    row = _create(session)
    assert row is winner
    assert session.added == []
    assert session.commits == 0
    assert session.locked is False
