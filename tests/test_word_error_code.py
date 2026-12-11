"""Bổ sung từ lỗi rõ mã nguyên nhân."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

from app.routers.deps import service_error_handler
from app.services.errors import ValidationError


def test_word_error_code_exposed():
    request = SimpleNamespace(
        method="POST", url=SimpleNamespace(path="/words/custom")
    )
    exc = ValidationError(
        "Mặt chữ và cách đọc không được trống.", reason="word_empty"
    )
    response = asyncio.run(service_error_handler(request, exc))
    assert b"word_empty" in response.body
    assert "không được trống".encode() in response.body
