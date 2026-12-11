"""Hàng đợi API nặng chống sập: giới hạn đồng thời + timeout chờ.

Giám đốc Backend giao 11/12 phối hợp Bảo mật: catalog/full,
sync/full, sync/push tối đa 3 request chạy cùng lúc, request
thừa xếp hàng chờ tối đa 5 giây rồi trả 503 để client thử lại,
không dồn DB/CPU làm sập instance nhỏ. Dữ liệu Kho đã cache RAM,
hàng đợi chỉ chặn bão request đồng thời.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from fastapi import HTTPException

HEAVY_MAX_CONCURRENT = 3
HEAVY_QUEUE_TIMEOUT_SECONDS = 5.0

_semaphore = asyncio.Semaphore(HEAVY_MAX_CONCURRENT)


async def heavy_api_slot() -> AsyncIterator[None]:
    """Dependency giữ 1 suất API nặng, hết suất chờ có timeout."""
    try:
        await asyncio.wait_for(
            _semaphore.acquire(),
            timeout=HEAVY_QUEUE_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        raise HTTPException(
            status_code=503,
            detail="Hệ thống đang bận, thử lại sau ít giây.",
        ) from None
    try:
        yield
    finally:
        _semaphore.release()
