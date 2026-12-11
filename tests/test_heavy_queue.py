"""Hàng đợi API nặng: giới hạn đồng thời, timeout trả 503."""

from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from app import heavy_queue


def test_heavy_queue_timeout(monkeypatch):
    async def body():
        monkeypatch.setattr(
            heavy_queue, "HEAVY_QUEUE_TIMEOUT_SECONDS", 0.05
        )
        slots = [heavy_queue.heavy_api_slot() for _ in range(3)]
        for slot in slots:
            await slot.__anext__()
        with pytest.raises(HTTPException) as exc:
            await heavy_queue.heavy_api_slot().__anext__()
        assert exc.value.status_code == 503
        for slot in slots:
            await slot.aclose()

    asyncio.run(body())
