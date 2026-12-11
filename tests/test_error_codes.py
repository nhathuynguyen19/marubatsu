"""Test chuan hoa ma loi: enum CONSTANT dung o router + middleware."""

from __future__ import annotations

import asyncio
import json

from app.constants import CLIENT_REASON_CODES, ErrorCode


def test_error_code_values_stable():
    assert ErrorCode.NOT_FOUND == "not_found"
    assert ErrorCode.EMAIL_TAKEN == "email_taken"
    assert ErrorCode.USERNAME_TAKEN == "username_taken"
    assert ErrorCode.RATE_LIMITED == "rate_limited"
    assert ErrorCode.INTERNAL_ERROR == "internal_error"
    # Moi gia tri la snake_case, khong trung.
    values = [code.value for code in ErrorCode]
    assert len(values) == len(set(values))
    assert all(value == value.lower() and " " not in value for value in values)
    assert CLIENT_REASON_CODES <= set(values)


def test_router_error_map_uses_enum():
    from app.routers.deps import _ERROR_MAP
    from app.services.errors import (
        AccountLockedError,
        EmailTakenError,
        NotFoundError,
        ServiceError,
        UsernameTakenError,
        ValidationError,
    )

    assert _ERROR_MAP[NotFoundError] == (404, ErrorCode.NOT_FOUND)
    assert _ERROR_MAP[ValidationError] == (422, ErrorCode.VALIDATION_ERROR)
    assert _ERROR_MAP[EmailTakenError] == (422, ErrorCode.EMAIL_TAKEN)
    assert _ERROR_MAP[UsernameTakenError] == (409, ErrorCode.USERNAME_TAKEN)
    assert _ERROR_MAP[AccountLockedError] == (423, ErrorCode.ACCOUNT_LOCKED)
    assert _ERROR_MAP[ServiceError] == (400, ErrorCode.SERVICE_ERROR)
    assert all(isinstance(code, ErrorCode) for _status, code in _ERROR_MAP.values())


def test_service_error_handler_reason_code():
    from app.routers.deps import service_error_handler
    from app.services.errors import NotFoundError, ValidationError

    class _Request:
        method = "GET"

        class url:
            path = "/kho/words/x"

    response = asyncio.run(
        service_error_handler(
            _Request(), NotFoundError("Khong co tu nay.", reason="word_not_found")
        )
    )
    assert response.status_code == 404
    assert json.loads(response.body)["code"] == "word_not_found"

    # Reason noi bo khong nam trong CLIENT_REASON_CODES thi giu code mac dinh.
    response = asyncio.run(
        service_error_handler(
            _Request(), ValidationError("Sai du lieu.", reason="expired_token")
        )
    )
    assert json.loads(response.body)["code"] == "validation_error"


def test_middleware_error_codes():
    import inspect

    import app.heavy_queue as heavy_queue
    import app.payload_guard as payload_guard
    import app.rate_limit as rate_limit

    for module, codes in [
        (rate_limit, [ErrorCode.RATE_LIMITED]),
        (heavy_queue, [ErrorCode.HEAVY_QUEUE_FULL, ErrorCode.HEAVY_QUEUE_TIMEOUT]),
        (payload_guard, [ErrorCode.PAYLOAD_TOO_LARGE, ErrorCode.REQUEST_TIMEOUT]),
    ]:
        source = inspect.getsource(module)
        for code in codes:
            assert f"ErrorCode.{code.name}" in source
        assert '"code": "' not in source
