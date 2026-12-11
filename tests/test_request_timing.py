"""Kiểm thử RequestTimingMiddleware: middleware ASGI thuần ghi một dòng log INFO cho mỗi yêu cầu HTTP gồm method, path, status và duration_ms, không ghi query string, vẫn ghi status=500 khi ứng dụng nêu ngoại lệ rồi tiếp tục ném lại, và bỏ qua các scope không phải HTTP."""

import logging
import re

import pytest

from app.request_timing import RequestTimingMiddleware
from tests.world import run


@pytest.fixture(autouse=True)
def _enable_timing_logger():
    # Alembic fileConfig trong test tich hop tat cac logger da ton tai
    # (disable_existing_loggers) — bat lai de caplog bat duoc ban ghi.
    logger = logging.getLogger("app.request_timing")
    was_disabled = logger.disabled
    logger.disabled = False
    yield
    logger.disabled = was_disabled


def test_logs_method_path_status_duration(caplog):
    sent = []

    async def app(scope, receive, send):
        await send(
            {"type": "http.response.start", "status": 200, "headers": []}
        )
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/sync/full",
        "query_string": b"since=secret",
        "headers": [],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }

    middleware = RequestTimingMiddleware(app)

    with caplog.at_level(logging.INFO, logger="app.request_timing"):
        run(middleware(scope, receive, send))

    assert sent[0]["type"] == "http.response.start"
    assert sent[0]["status"] == 200
    assert sent[-1]["type"] == "http.response.body"
    assert sent[-1]["body"] == b"ok"

    records = [r for r in caplog.records if r.name == "app.request_timing"]
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    message = records[0].getMessage()
    assert "method=GET" in message
    assert "path=/sync/full" in message
    assert "status=200" in message
    assert "duration_ms=" in message
    assert re.search(r"duration_ms=\d+\.\d(?!\d)", message)
    assert "secret" not in message
    assert "since" not in message


def test_logs_error_status(caplog):
    sent = []

    async def app(scope, receive, send):
        await send(
            {"type": "http.response.start", "status": 401, "headers": []}
        )
        await send({"type": "http.response.body", "body": b"unauthorized"})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/sync/push",
        "query_string": b"",
        "headers": [],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }

    middleware = RequestTimingMiddleware(app)

    with caplog.at_level(logging.INFO, logger="app.request_timing"):
        run(middleware(scope, receive, send))

    assert sent[0]["type"] == "http.response.start"
    assert sent[0]["status"] == 401
    assert sent[-1]["type"] == "http.response.body"
    assert sent[-1]["body"] == b"unauthorized"

    records = [r for r in caplog.records if r.name == "app.request_timing"]
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    message = records[0].getMessage()
    assert "method=POST" in message
    assert "path=/sync/push" in message
    assert "status=401" in message
    assert "duration_ms=" in message


def test_exception_logs_500_and_reraises(caplog):
    sent = []

    async def app(scope, receive, send):
        raise RuntimeError("boom")

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/sync/full",
        "query_string": b"",
        "headers": [],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }

    middleware = RequestTimingMiddleware(app)

    with caplog.at_level(logging.INFO, logger="app.request_timing"):
        with pytest.raises(RuntimeError):
            run(middleware(scope, receive, send))

    records = [r for r in caplog.records if r.name == "app.request_timing"]
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    message = records[0].getMessage()
    assert "method=GET" in message
    assert "path=/sync/full" in message
    assert "status=500" in message
    assert "duration_ms=" in message


def test_non_http_scope_no_log(caplog):
    called = []
    sent = []

    async def app(scope, receive, send):
        called.append(scope)
        await send({"type": "lifespan.startup.complete"})

    async def receive():
        return {"type": "lifespan.startup"}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "lifespan",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
    }

    middleware = RequestTimingMiddleware(app)

    with caplog.at_level(logging.INFO, logger="app.request_timing"):
        run(middleware(scope, receive, send))

    assert len(called) == 1
    assert called[0]["type"] == "lifespan"
    assert sent == [{"type": "lifespan.startup.complete"}]

    records = [r for r in caplog.records if r.name == "app.request_timing"]
    assert records == []
