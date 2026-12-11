"""P0 payload/limit sync feedback, P1 timeout (Giám đốc giao 11/12).

- Body /sync và /feedback tối đa 2MB, quá trả 413.
- Request tối đa 30 giây, quá trả 503 thay vì treo instance.
"""

from __future__ import annotations

from app.constants import ErrorCode

import asyncio

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

MAX_PAYLOAD_BYTES = 2 * 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 30.0
_GUARDED_PREFIXES = ("/sync", "/feedback")


class PayloadGuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith(_GUARDED_PREFIXES):
            length = request.headers.get("content-length")
            if length is not None:
                try:
                    if int(length) > MAX_PAYLOAD_BYTES:
                        return JSONResponse(
                            status_code=413,
                            content={
                                "code": ErrorCode.PAYLOAD_TOO_LARGE,
                                "message": "Dữ liệu gửi lên quá lớn.",
                            },
                        )
                except ValueError:
                    pass
        try:
            return await asyncio.wait_for(
                call_next(request),
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            return JSONResponse(
                status_code=503,
                content={
                    "code": ErrorCode.REQUEST_TIMEOUT,
                    "message": "Hệ thống đang bận, thử lại sau ít giây.",
                },
            )
