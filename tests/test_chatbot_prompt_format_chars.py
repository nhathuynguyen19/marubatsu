"""Van ban system prompt Admin chua ky tu dinh dang Cf.

validate_prompt + label/note create_draft chi strip + NFC (#859)
va chan NUL: ky tu Cf (U+200B/U+FEFF/U+202E/U+2066) lot nguyen
van. Chi dan vo hinh trong prompt Admin ra soat khong thay nhung
ban active gui nguyen van cho provider; bidi dao chieu hien thi
thu tu doc khac thu tu gui; label toan Cf qua kiem trong thanh
nhan trang. Chan Cf truoc mutation nhu #873/#874, khong tu loai
bo lang le; van ban sach/NFC/khoang trang ben trong/fullwidth
giu nguyen, khong NFKC.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest

from app.chatbot_prompt import DEFAULT_PROMPT_LABEL, DEFAULT_SYSTEM_PROMPT
from app.services import chatbot_prompt as svc
from app.services.errors import ValidationError

ZWSP = "\u200b"
BOM = "\ufeff"
RLO = "\u202e"
LRI = "\u2066"
CLEAN = "Bạn là trợ lý tiếng Nhật, trả lời ngắn gọn."


class _FakeSession:
    def __init__(self):
        self.added = []

    async def execute(self, *_args, **_kwargs):
        return None

    async def scalar(self, stmt, *_args, **_kwargs):
        # Dedupe nháp trùng (đợt 3) hỏi content_sha256: chưa có.
        if "content_sha256" in str(stmt):
            return None
        return 12

    def add(self, row):
        self.added.append(row)

    async def flush(self):
        return None

    async def commit(self):
        return None

    async def refresh(self, _row):
        return None


def _draft(content, label=None, note=None):
    session = _FakeSession()
    row = asyncio.run(svc.create_draft(
        session, content=content, label=label, note=note,
        actor_id=uuid.uuid4(), ip=None,
    ))
    return session, row


@pytest.mark.parametrize("cf", [ZWSP, BOM, RLO, LRI])
def test_prompt_with_format_chars_blocked(cf):
    with pytest.raises(ValidationError) as exc:
        svc.validate_prompt(f"Bạn là trợ lý{cf} tiếng Nhật, trả lời ngắn.")
    assert exc.value.reason == "prompt_format_chars"


def test_draft_label_note_format_chars_blocked_before_mutation():
    for label, note in [
        (f"Bản thử{ZWSP}nghiệm", None),
        (ZWSP * 3, None),
        (None, f"Ghi chú{RLO} kiểm tra"),
    ]:
        session = _FakeSession()
        with pytest.raises(ValidationError) as exc:
            asyncio.run(svc.create_draft(
                session, content=CLEAN, label=label, note=note,
                actor_id=uuid.uuid4(), ip=None,
            ))
        assert exc.value.reason == "prompt_format_chars"
        assert session.added == []


def test_clean_prompt_label_note_unchanged_no_nfkc():
    session, row = _draft(
        "Nội dung  prompt   giữ khoảng trắng trong.",
        label="Bản thử nghiệm", note="Ghi chú kiểm tra",
    )
    assert row.prompt_content == "Nội dung  prompt   giữ khoảng trắng trong."
    assert row.label == "Bản thử nghiệm"
    assert row.note == "Ghi chú kiểm tra"
    # Fullwidth khong gop ve ASCII (khong NFKC).
    assert svc.validate_prompt("ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴ") \
        == "ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴ"
    # Prompt mac dinh dong goi khong Cf: khoi phuc mac dinh giu nguyen.
    assert svc.validate_prompt(DEFAULT_SYSTEM_PROMPT) == \
        DEFAULT_SYSTEM_PROMPT.strip()
    _, row = _draft(DEFAULT_SYSTEM_PROMPT, label=DEFAULT_PROMPT_LABEL)
    assert row.label == DEFAULT_PROMPT_LABEL
