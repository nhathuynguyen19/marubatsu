"""P0 payload/limit sync feedback, P1 timeout (Giám đốc giao 11/12).

- Body /sync và /feedback tối đa 2MB, quá trả 413. Trần tính theo
  byte thật của body stream, không chỉ header Content-Length:
  chunked/thiếu header hoặc header khai nhỏ hơn byte thật vẫn bị
  chặn trước khi endpoint ghi dữ liệu.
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
_BODY_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _payload_too_large() -> JSONResponse:
    return JSONResponse(
        status_code=413,
        content={
            "code": ErrorCode.PAYLOAD_TOO_LARGE,
            "message": "Dữ liệu gửi lên quá lớn.",
        },
    )


class PayloadGuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        async def _dispatch():
            if request.url.path.startswith(_GUARDED_PREFIXES):
                length = request.headers.get("content-length")
                if length is not None:
                    try:
                        if int(length) > MAX_PAYLOAD_BYTES:
                            return _payload_too_large()
                    except ValueError:
                        pass
                if request.method in _BODY_METHODS:
                    body = bytearray()
                    async for chunk in request.stream():
                        if len(body) + len(chunk) > MAX_PAYLOAD_BYTES:
                            return _payload_too_large()
                        body.extend(chunk)
                    # BaseHTTPMiddleware replay _body cho downstream;
                    # thiếu dòng này endpoint sẽ nhận body rỗng vì
                    # stream đã bị middleware tiêu thụ để đếm byte.
                    request._body = bytes(body)
            return await call_next(request)

        try:
            return await asyncio.wait_for(
                _dispatch(),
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
