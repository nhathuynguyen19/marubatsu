"""Van ban system prompt Admin chua chuan hoa NFC.

validate_prompt + label/note trong create_draft chi strip: Admin
gui tieng Viet dang NFD (macOS/iOS hay sinh) thi prompt/label/note
luu nguyen van NFD, content_sha256 khac ban NFC cung noi dung
(ETag/hash lech tuy may), cat label/note truoc NFC co the cat giua
chuoi ket hop. Chuan hoa NFC sau strip, cat tran sau NFC; trong
label -> mac dinh, note trong -> None, chan ngan/dai giu nguyen,
khoang trang ben trong giu nguyen, fullwidth khong gop (khong NFKC).
"""

from __future__ import annotations

import asyncio
import hashlib
import unicodedata
import uuid

import pytest

from app.services import chatbot_prompt as svc
from app.services.errors import ValidationError


def _nfd(text: str) -> str:
    return unicodedata.normalize("NFD", text)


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
    return row


def test_draft_nfd_stored_nfc_and_hash_matches_nfc():
    content = "Bạn là trợ lý tiếng Nhật, trả lời ngắn gọn."
    row = _draft(
        f"  {_nfd(content)}  ",
        label=_nfd("Bản thử nghiệm"),
        note=_nfd("Ghi chú kiểm tra"),
    )
    assert row.prompt_content == content
    assert row.label == "Bản thử nghiệm"
    assert row.note == "Ghi chú kiểm tra"
    assert row.content_sha256 == hashlib.sha256(
        content.encode("utf-8")).hexdigest()


def test_label_note_cap_after_nfc_not_mid_combining():
    # 119 ky tu + "ế" dang NFD (3 code point): cat 120 truoc NFC
    # de lai chuoi ket hop dut; NFC truoc thi vua tron 120 ky tu.
    label = "a" * 119 + _nfd("ế") + "x"
    row = _draft("Nội dung prompt đủ dài để lưu nháp.", label=label)
    assert row.label == "a" * 119 + "ế"
    assert len(row.label) == 120


def test_blank_and_guards_unchanged_no_nfkc():
    row = _draft(
        "Nội dung  prompt   giữ khoảng trắng trong.",
        label="   ", note="  ",
    )
    assert row.prompt_content == "Nội dung  prompt   giữ khoảng trắng trong."
    assert row.label == "Bản nháp 13"
    assert row.note is None
    # Fullwidth khong gop ve ASCII (khong NFKC).
    assert svc.validate_prompt("ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴ") \
        == "ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴ"
    with pytest.raises(ValidationError):
        svc.validate_prompt("  ngắn  ")
