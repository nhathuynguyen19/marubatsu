"""Audit API spam đợt 3 — feedback/chatbot prompt (Chủ tịch 22:12 15/12/2026).

Exact-sequence các đường lọt sau đợt 0/1/2:
- Gửi góp ý trùng hệt (double-click/retry/spam) tạo nhiều dòng.
- PATCH /feedback/{id} vòng qua trần trả lời + validate link/script
  + cửa sổ sửa + chuyển trạng thái của Manager service.
- Nháp system prompt trùng nội dung tạo dòng + audit mỗi lần;
  kích hoạt bản đang active vẫn ghi audit/flip mỗi lần.
Không spam production: World giả + fake session, dữ liệu giả.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.models.chatbot_prompt import ChatbotPromptVersion
from app.services import chatbot_prompt as prompt_svc
from app.services.errors import (
    ConflictError,
    RateLimitedError,
    ValidationError,
)
from tests.world import World, run, utc


def _user(w: World, email="spam3@x.co"):
    res = run(w.auth.register(
        email=email, password="Matkhau123!", name="Test", consent=True,
    ))
    run(w.auth.verify_email(token=w.mailer.sent[-1].token))
    return run(w.users.get_by_id(res.user_id))


def test_feedback_duplicate_identical_is_idempotent_per_user():
    w = World()
    user = _user(w)
    first = run(w.feedback_svc.create_feedback(
        user.id, type="bug", content="nút Học không bấm được",
        page="/study",
    ))
    # Spam/double-click/retry trùng hệt trong 1 giờ: cùng một dòng.
    for _ in range(4):
        again = run(w.feedback_svc.create_feedback(
            user.id, type="bug", content="  nút Học không bấm được  ",
            page="/study",
        ))
        assert again.id == first.id
    rows = run(w.feedback_svc.list_mine(user.id))
    assert len(rows) == 1
    # Nội dung khác vẫn gửi được (dùng thật không khóa oan).
    other = run(w.feedback_svc.create_feedback(
        user.id, type="bug", content="lỗi khác hẳn", page="/study",
    ))
    assert other.id != first.id
    # Hết cửa sổ 1 giờ: gửi lại nội dung cũ được dòng mới.
    first.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
    later = run(w.feedback_svc.create_feedback(
        user.id, type="bug", content="nút Học không bấm được",
        page="/study",
    ))
    assert later.id != first.id


def test_feedback_guest_duplicate_cooldown_per_client():
    w = World()
    run(w.feedback_svc.create_feedback(
        None, type="other", content="spam khách", client_key="1.2.3.4",
    ))
    with pytest.raises(ValidationError, match="trùng"):
        run(w.feedback_svc.create_feedback(
            None, type="other", content="spam khách",
            client_key="1.2.3.4",
        ))
    # Khách khác IP / nội dung khác vẫn gửi được.
    run(w.feedback_svc.create_feedback(
        None, type="other", content="spam khách", client_key="5.6.7.8",
    ))
    run(w.feedback_svc.create_feedback(
        None, type="other", content="góp ý khác", client_key="1.2.3.4",
    ))


def test_patch_feedback_reply_uses_manager_guards():
    w = World()
    user = _user(w)
    manager_id = uuid.uuid4()
    row = run(w.feedback_svc.create_feedback(
        user.id, type="bug", content="lỗi thật",
    ))
    # Link ngoài domain Marubatsu / script: chặn như Manager service.
    with pytest.raises(ValidationError):
        run(w.feedback_svc.update_feedback(
            row.id, is_admin=True, actor_id=manager_id,
            actor_role="manager",
            admin_reply="xem https://evil.example/phish",
        ))
    with pytest.raises(ValidationError):
        run(w.feedback_svc.update_feedback(
            row.id, is_admin=True, actor_id=manager_id,
            actor_role="manager",
            admin_reply="<script>alert(1)</script>",
        ))
    # Trả lời hợp lệ qua PATCH vẫn được.
    updated = run(w.feedback_svc.update_feedback(
        row.id, is_admin=True, actor_id=manager_id,
        actor_role="manager", admin_reply="Đã ghi nhận, cảm ơn bạn.",
    ))
    assert updated.admin_reply == "Đã ghi nhận, cảm ơn bạn."
    # Manager khác sửa trả lời ngoài cửa sổ/chủ: chặn.
    with pytest.raises(ConflictError):
        run(w.feedback_svc.update_feedback(
            row.id, is_admin=True, actor_id=uuid.uuid4(),
            actor_role="manager", admin_reply="sửa trộm",
        ))
    # Chuyển trạng thái ngược quy tắc (resolved -> new) bị chặn.
    run(w.feedback_svc.update_feedback(
        row.id, is_admin=True, actor_id=manager_id,
        actor_role="manager", status="resolved",
    ))
    with pytest.raises(ValidationError):
        run(w.feedback_svc.update_feedback(
            row.id, is_admin=True, actor_id=manager_id,
            actor_role="manager", status="new",
        ))


def test_patch_feedback_reply_rate_limit_shared():
    w = World()
    user = _user(w, "spam3b@x.co")
    manager_id = uuid.uuid4()
    # 30 trả lời/giờ như Manager service; lần 31 qua PATCH bị 429.
    for i in range(30):
        row = w.feedback(user.id, content=f"góp ý {i}",
                         created_at=utc(2026, 12, 5))
        run(w.feedback_svc.update_feedback(
            row.id, is_admin=True, actor_id=manager_id,
            actor_role="manager", admin_reply=f"trả lời {i}",
        ))
    row = w.feedback(user.id, content="góp ý thừa",
                     created_at=utc(2026, 12, 5))
    with pytest.raises(RateLimitedError):
        run(w.feedback_svc.update_feedback(
            row.id, is_admin=True, actor_id=manager_id,
            actor_role="manager", admin_reply="trả lời thừa",
        ))


class _FakePromptSession:
    """Session giả tối thiểu cho chatbot_prompt service (không PG)."""

    def __init__(self):
        self.rows: list[ChatbotPromptVersion] = []
        self.audits: list = []
        self._next_no = 0

    async def execute(self, stmt):
        return None

    async def scalar(self, stmt):
        text = str(stmt)
        if "content_sha256" in text:
            params = stmt.compile().params.values()
            sha = next(
                (v for v in params
                 if isinstance(v, str) and len(v) == 64), None)
            return next(
                (r for r in self.rows
                 if r.content_sha256 == sha
                 and r.status in ("draft", "active")), None)
        if "max" in text:
            return max((r.version_no for r in self.rows), default=0)
        if "is_default" in text:
            return next(
                (r for r in self.rows if r.is_default), None)
        if "status" in text:
            return next(
                (r for r in self.rows if r.status == "active"), None)
        return None

    async def scalars(self, stmt):
        return _Scalars(self.rows)

    def add(self, obj):
        if isinstance(obj, ChatbotPromptVersion):
            self.rows.append(obj)
        else:
            self.audits.append(obj)

    async def flush(self):
        for r in self.rows:
            if r.id is None:
                r.id = uuid.uuid4()
            if r.created_at is None:
                r.created_at = datetime.now(timezone.utc)

    async def commit(self):
        await self.flush()

    async def refresh(self, obj):
        return None

    async def get(self, model, pk):
        return next((r for r in self.rows if r.id == pk), None)


class _Scalars:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return list(self._rows)


PROMPT = "Bạn là trợ lý tiếng Nhật của Marubatsu, trả lời ngắn gọn."


def test_prompt_draft_duplicate_content_idempotent():
    s = _FakePromptSession()
    actor = uuid.uuid4()
    first = run(prompt_svc.create_draft(
        s, content=PROMPT, label="nháp", note=None,
        actor_id=actor, ip="1.2.3.4",
    ))
    for _ in range(4):
        again = run(prompt_svc.create_draft(
            s, content=PROMPT, label="nháp spam", note=None,
            actor_id=actor, ip="1.2.3.4",
        ))
        assert again.id == first.id
    assert len(s.rows) == 1
    assert len(s.audits) == 1
    # Nội dung khác vẫn tạo nháp mới.
    other = run(prompt_svc.create_draft(
        s, content=PROMPT + " Thêm ví dụ.", label="khác", note=None,
        actor_id=actor, ip="1.2.3.4",
    ))
    assert other.id != first.id


def test_prompt_activate_already_active_no_audit_spam():
    s = _FakePromptSession()
    actor = uuid.uuid4()
    row = run(prompt_svc.create_draft(
        s, content=PROMPT, label="nháp", note=None,
        actor_id=actor, ip=None,
    ))
    run(prompt_svc.activate_version(
        s, version_id=row.id, actor_id=actor, ip=None))
    audits_after_first = len(s.audits)
    for _ in range(4):
        again = run(prompt_svc.activate_version(
            s, version_id=row.id, actor_id=actor, ip=None))
        assert again.status == "active"
    assert len(s.audits) == audits_after_first


def test_prompt_draft_and_activate_rate_limit_per_admin():
    s = _FakePromptSession()
    actor = uuid.uuid4()
    rows = []
    for i in range(20):
        rows.append(run(prompt_svc.create_draft(
            s, content=f"{PROMPT} Bản {i}.", label=f"b{i}", note=None,
            actor_id=actor, ip=None,
        )))
    with pytest.raises(RateLimitedError):
        run(prompt_svc.create_draft(
            s, content=f"{PROMPT} Bản thừa.", label="thừa", note=None,
            actor_id=actor, ip=None,
        ))
    # Admin khác không bị khóa oan.
    run(prompt_svc.create_draft(
        s, content=f"{PROMPT} Admin khác.", label="khác", note=None,
        actor_id=uuid.uuid4(), ip=None,
    ))
