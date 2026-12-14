"""P0 payload sync/feedback, P1 timeout.

Regression 15/12/2026: trần 2MB phải tính theo byte thật của body
stream, không chỉ tin header Content-Length (chunked/thiếu header
hoặc header khai nhỏ hơn byte thật không được né guard).
"""

import asyncio
import hashlib
import json

from fastapi import FastAPI, Request

from app.payload_guard import MAX_PAYLOAD_BYTES, PayloadGuardMiddleware
from app.schemas import SyncPushIn


def test_payload_limits():
    assert MAX_PAYLOAD_BYTES == 2 * 1024 * 1024
    assert SyncPushIn().progress == []
    try:
        SyncPushIn(progress=[{}] * 3001)
        raise AssertionError("phải chặn progress quá 3000")
    except Exception:
        pass


def _make_app(calls):
    app = FastAPI()
    app.add_middleware(PayloadGuardMiddleware)

    @app.post("/sync/push")
    @app.post("/feedback")
    @app.post("/other")
    @app.put("/auth/me/avatar")
    @app.post("/auth/login")
    async def echo(request: Request):
        body = await request.body()
        calls.append(request.url.path)
        return {
            "path": request.url.path,
            "length": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        }

    return app


async def _call(app, path, chunks, content_length=None, method="POST"):
    headers = [(b"host", b"testserver")]
    if content_length is not None:
        headers.append((b"content-length", str(content_length).encode()))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }
    messages = [
        {"type": "http.request", "body": chunk, "more_body": True}
        for chunk in chunks
    ]
    messages.append({"type": "http.request", "body": b"", "more_body": False})
    sent = []

    async def receive():
        return messages.pop(0)

    async def send(message):
        sent.append(message)

    await app(scope, receive, send)
    status = next(
        message["status"]
        for message in sent
        if message["type"] == "http.response.start"
    )
    body = b"".join(
        message.get("body", b"")
        for message in sent
        if message["type"] == "http.response.body"
    )
    return status, json.loads(body)


def _chunks(body, size=256 * 1024):
    return [body[index : index + size] for index in range(0, len(body), size)]


def test_payload_guard_counts_actual_streamed_bytes():
    calls = []
    app = _make_app(calls)

    # Chunked/thiếu Content-Length, body hợp lệ: qua nguyên byte.
    valid = b'{"type":"bug","content":"ok"}'
    status, payload = asyncio.run(_call(app, "/feedback", _chunks(valid, 5)))
    assert status == 200
    assert payload["length"] == len(valid)
    assert payload["sha256"] == hashlib.sha256(valid).hexdigest()
    assert calls == ["/feedback"]

    # Đúng biên 2MB vẫn qua.
    exact = b"x" * MAX_PAYLOAD_BYTES
    status, payload = asyncio.run(_call(app, "/sync/push", _chunks(exact)))
    assert status == 200
    assert payload["length"] == MAX_PAYLOAD_BYTES
    assert calls == ["/feedback", "/sync/push"]

    # Chunked quá trần: 413 trước endpoint, không ghi dữ liệu.
    too_large = b"x" * (MAX_PAYLOAD_BYTES + 1)
    status, payload = asyncio.run(_call(app, "/feedback", _chunks(too_large)))
    assert status == 413
    assert payload["code"] == "payload_too_large"
    assert calls == ["/feedback", "/sync/push"]

    # Header khai nhỏ hơn byte thật cũng không né được trần.
    status, payload = asyncio.run(
        _call(app, "/sync/push", _chunks(too_large), content_length=2)
    )
    assert status == 413
    assert payload["code"] == "payload_too_large"
    assert calls == ["/feedback", "/sync/push"]

    # Header khai quá trần vẫn bị chặn ngay như trước.
    status, payload = asyncio.run(
        _call(
            app,
            "/feedback",
            [valid],
            content_length=MAX_PAYLOAD_BYTES + 1,
        )
    )
    assert status == 413
    assert payload["code"] == "payload_too_large"
    assert calls == ["/feedback", "/sync/push"]

    # Mọi đường ghi đều có trần: ngoài sync/feedback cũng 413
    # trước endpoint (auth/admin/study... không nhận body khổng lồ
    # vào RAM rồi mới tới schema bounds).
    status, payload = asyncio.run(_call(app, "/other", _chunks(too_large)))
    assert status == 413
    assert payload["code"] == "payload_too_large"
    assert calls == ["/feedback", "/sync/push"]

    status, payload = asyncio.run(
        _call(app, "/auth/login", _chunks(too_large))
    )
    assert status == 413
    assert calls == ["/feedback", "/sync/push"]

    # Avatar: file đúng trần 2MB + overhead multipart vẫn qua
    # (detect_avatar giữ trần file), quá trần + overhead thì 413.
    avatar_ok = b"x" * (MAX_PAYLOAD_BYTES + 1024)
    status, payload = asyncio.run(
        _call(app, "/auth/me/avatar", _chunks(avatar_ok), method="PUT")
    )
    assert status == 200
    assert payload["length"] == len(avatar_ok)
    assert calls == ["/feedback", "/sync/push", "/auth/me/avatar"]

    avatar_too_large = b"x" * (MAX_PAYLOAD_BYTES + 128 * 1024 + 1)
    status, payload = asyncio.run(
        _call(
            app, "/auth/me/avatar", _chunks(avatar_too_large), method="PUT"
        )
    )
    assert status == 413
    assert payload["code"] == "payload_too_large"
    assert calls == ["/feedback", "/sync/push", "/auth/me/avatar"]
