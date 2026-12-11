"""Middleware ASGI thuần đo thời gian xử lý của từng HTTP request.

Mục đích: chẩn đoán endpoint chậm/401 (vd /sync/*) từ log server chỉ
bằng method/path/status/duration_ms — không log query string, header,
body hay token nên không lộ dữ liệu nhạy cảm. ASGI thuần, không đệm
response (chỉ quan sát status ở http.response.start).
"""

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

logger = logging.getLogger("app.request_timing")

# Kiểu ASGI đơn giản cho app / receive / send.
Receive = Callable[..., Awaitable[Any]]
Send = Callable[..., Awaitable[Any]]
ASGIApp = Callable[[Any, Receive, Send], Awaitable[None]]


class RequestTimingMiddleware:
    """Ghi một dòng INFO cho mỗi HTTP request:
    ``request method=<METHOD> path=<PATH> status=<STATUS>
    duration_ms=<ms>``."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Receive, send: Send) -> None:
        # Chỉ xử lý HTTP; websocket/lifespan truyền qua nguyên vẹn,
        # không ghi log.
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "")
        path = scope.get("path", "")

        # Mặc định 500 nếu app lỗi trước khi gửi response start.
        status = 500

        async def _send(message: Any) -> None:
            # Chỉ quan sát status từ http.response.start, chuyển tiếp
            # message nguyên vẹn ngay (không đệm response).
            nonlocal status
            if message.get("type") == "http.response.start":
                status = int(message.get("status", 500))
            await send(message)

        start = time.perf_counter()
        try:
            await self.app(scope, receive, _send)
        finally:
            # Ghi đúng một dòng INFO kể cả khi có ngoại lệ; ngoại lệ
            # vẫn truyền tiếp cho tầng xử lý lỗi phía ngoài.
            duration_ms = (time.perf_counter() - start) * 1000.0
            logger.info(
                "request method=%s path=%s status=%s duration_ms=%.1f",
                method,
                path,
                status,
                duration_ms,
            )
