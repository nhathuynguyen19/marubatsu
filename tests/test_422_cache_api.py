"""422 bỏ input, Cache-Control API no-store."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from app.routers.deps import validation_error_handler
from app.security_headers import cache_control_for


def test_422_no_input_and_api_no_store():
    exc = SimpleNamespace(
        errors=lambda: [
            {
                "type": "missing",
                "loc": ("body", "password"),
                "msg": "Field required",
                "input": {"password": "secret"},
            }
        ]
    )
    response = asyncio.run(validation_error_handler(None, exc))
    assert response.status_code == 422
    assert b"secret" not in response.body
    assert b"input" not in response.body
    assert cache_control_for("/auth/me") == "no-store"
    assert cache_control_for("/sync/full") == "no-store"
