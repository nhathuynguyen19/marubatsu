"""Hàng đợi API nặng chống sập: giới hạn đồng thời + timeout chờ.

Giám đốc Backend giao 11/12 phối hợp Bảo mật: catalog/full,
sync/full, sync/push tối đa 3 request chạy cùng lúc, request
thừa xếp hàng chờ tối đa 5 giây rồi trả 503 để client thử lại,
không dồn DB/CPU làm sập instance nhỏ. Dữ liệu Kho đã cache RAM,
hàng đợi chỉ chặn bão request đồng thời.
"""

from __future__ import annotations

from app.constants import ErrorCode

import asyncio
import logging
import time
from collections.abc import AsyncIterator

from fastapi import HTTPException

HEAVY_MAX_CONCURRENT = 3
HEAVY_QUEUE_TIMEOUT_SECONDS = 5.0
HEAVY_MAX_WAITING = 30
logger = logging.getLogger("app.heavy_queue")
_waiting = 0
# Semaphore trong tiến trình chỉ đúng với 1 worker hiện tại;
# workers=2 thì trần thực tế thành 6 (Bảo mật rà 11/12).

_semaphore = asyncio.Semaphore(HEAVY_MAX_CONCURRENT)


async def heavy_api_slot() -> AsyncIterator[None]:
    """Dependency giữ 1 suất API nặng, hết suất chờ có timeout."""
    global _waiting
    if _waiting >= HEAVY_MAX_WAITING:
        logger.info("heavy_queue_full waiting=%s", _waiting)
        raise HTTPException(
            status_code=503,
            detail={
                "code": ErrorCode.HEAVY_QUEUE_FULL,
                "message": "Hệ thống đang bận, thử lại sau ít giây.",
            },
            headers={"Retry-After": "5"},
        )
    _waiting += 1
    started = time.monotonic()
    try:
        await asyncio.wait_for(
            _semaphore.acquire(),
            timeout=HEAVY_QUEUE_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        logger.info(
            "heavy_queue_timeout wait_ms=%.0f",
            (time.monotonic() - started) * 1000,
        )
        raise HTTPException(
            status_code=503,
            detail={
                "code": ErrorCode.HEAVY_QUEUE_TIMEOUT,
                "message": "Hệ thống đang bận, thử lại sau ít giây.",
            },
            headers={"Retry-After": "5"},
        ) from None
    finally:
        _waiting -= 1
    try:
        yield
    finally:
        _semaphore.release()
