import asyncio
import json

from app.constants import ErrorCode
from app.routers.deps import http_error_handler
from fastapi import HTTPException


def test_error_code_values_stable():
    assert ErrorCode.USERNAME_TAKEN == "username_taken"
    assert ErrorCode.INTERNAL_ERROR == "internal_error"


def test_http_error_no_detail_field():
    response = asyncio.run(
        http_error_handler(None, HTTPException(404, detail="secret path"))
    )
    body = json.loads(response.body)
    assert body == {"code": "not_found", "message": "Không tìm thấy."}
    assert "detail" not in body
    assert "secret" not in response.body.decode()


def test_dict_detail_loose_code_and_sensitive_message_blocked():
    response = asyncio.run(
        http_error_handler(
            None,
            HTTPException(
                500,
                detail={"code": "secret_code", "message": "token abc"},
            ),
        )
    )
    body = json.loads(response.body)
    assert body["code"] == "service_error"
    assert "secret" not in response.body.decode()
    assert "token abc" not in response.body.decode()
