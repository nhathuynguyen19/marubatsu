"""Response lỗi không lộ chi tiết nội bộ/dữ liệu user khác."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from app.routers.deps import unhandled_error_handler


def test_unhandled_error_generic():
    request = SimpleNamespace(
        method="GET",
        url=SimpleNamespace(path="/sync/full"),
    )
    response = asyncio.run(
        unhandled_error_handler(
            request, RuntimeError("secret sql user@example.com")
        )
    )
    assert response.status_code == 500
    assert b"secret" not in response.body
    assert b"example.com" not in response.body
