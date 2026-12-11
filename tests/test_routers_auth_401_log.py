"""Test log lý do 401 — phân biệt thiếu/hết hạn/sai token từ log.

Log dòng ``auth_failed method=.. path=.. status=.. reason=..``
(logger app.auth), không token/email. Thiếu header giữ nguyên
response FastAPI mặc định 401 {"detail": "Not authenticated"}.
File xếp sau test_integration_postgres vì import deps/app.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.services.auth import create_access_token
from app.services.errors import AuthenticationError
from tests.world import TEST_SECRET_KEY, run, seed_basic, utc


@pytest.fixture(autouse=True)
def _enable_auth_logger():
    # Alembic fileConfig trong test tích hợp tắt logger đã tồn tại.
    logger = logging.getLogger("app.auth")
    was_disabled = logger.disabled
    logger.disabled = False
    yield
    logger.disabled = was_disabled


def _records(caplog):
    return [r for r in caplog.records if r.name == "app.auth"]


def test_missing_token_logs_reason_and_keeps_401_shape(caplog):
    from app.routers import deps

    request = SimpleNamespace(
        method="GET", url=SimpleNamespace(path="/sync/full")
    )
    with caplog.at_level(logging.INFO, logger="app.auth"):
        with pytest.raises(HTTPException) as exc_info:
            run(deps._require_token(request, token=None))
    exc = exc_info.value
    assert exc.status_code == 401
    assert exc.detail == "Not authenticated"
    assert exc.headers == {"WWW-Authenticate": "Bearer"}
    records = _records(caplog)
    assert len(records) == 1
    message = records[0].getMessage()
    assert "path=/sync/full" in message
    assert "status=401" in message
    assert "reason=missing_token" in message


def test_expired_and_invalid_token_reasons():
    w = seed_basic()
    expired = create_access_token(
        user_id=uuid4(),
        role="user",
        secret_key=TEST_SECRET_KEY,
        expires_at=utc(2020, 1, 1),
        issued_at=utc(2019, 1, 1),
    )
    with pytest.raises(AuthenticationError) as exc_info:
        w.auth.decode_access_token(token=expired)
    assert exc_info.value.reason == "expired_token"
    with pytest.raises(AuthenticationError) as exc_info:
        w.auth.decode_access_token(token="khong-phai-jwt")
    assert exc_info.value.reason == "invalid_token"


def test_service_error_handler_logs_401_reason(caplog):
    from app.routers import deps

    request = SimpleNamespace(
        method="POST", url=SimpleNamespace(path="/auth/refresh")
    )
    exc = AuthenticationError(
        "Refresh token đã hết hạn.", reason="refresh_token_expired"
    )
    with caplog.at_level(logging.INFO, logger="app.auth"):
        response = run(deps.service_error_handler(request, exc))
    assert response.status_code == 401
    records = _records(caplog)
    assert len(records) == 1
    message = records[0].getMessage()
    assert "method=POST" in message
    assert "path=/auth/refresh" in message
    assert "reason=refresh_token_expired" in message
    # Không lộ token/email trong log lý do.
    assert "Refresh token đã hết hạn" not in message
