"""Unit test BrevoMailer — fake Brevo bằng httpx.MockTransport."""

from __future__ import annotations

import json
import logging

import httpx
import pytest

from app.services.auth import BrevoMailer
from app.services.errors import ServiceError
from tests.world import run


def _mailer(handler, **kwargs):
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return BrevoMailer(
        api_key="xkeysib-test-key",
        sender_email="gui@marubatsu.local",
        client=client,
        **kwargs,
    )


def _ok_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(201, json={"messageId": "msg-123"})


def test_send_password_reset_posts_correct_payload():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["api_key"] = request.headers.get("api-key")
        seen["body"] = json.loads(request.content.decode())
        return _ok_response(request)

    mailer = _mailer(handler)
    run(mailer.send_password_reset(email="user@example.com", token="tok-rst-123"))
    assert seen["url"] == "https://api.brevo.com/v3/smtp/email"
    assert seen["api_key"] == "xkeysib-test-key"
    body = seen["body"]
    assert body["sender"] == {"name": "Marubatsu", "email": "gui@marubatsu.local"}
    assert body["to"] == [{"email": "user@example.com"}]
    assert body["subject"].startswith("Đặt lại mật khẩu")
    assert "/reset-password?token=tok-rst-123" in body["htmlContent"]
    assert "tok-rst-123" in body["textContent"]


def test_send_password_reset_uses_reset_link():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content.decode())
        return _ok_response(request)

    mailer = _mailer(handler)
    run(mailer.send_password_reset(email="user@example.com", token="tok-rst-1"))
    body = seen["body"]
    assert body["subject"].startswith("Đặt lại mật khẩu")
    assert "/reset-password?token=tok-rst-1" in body["htmlContent"]


def test_send_account_exists_notice_has_no_link():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content.decode())
        return _ok_response(request)

    mailer = _mailer(handler)
    run(mailer.send_account_exists_notice(email="user@example.com"))
    body = seen["body"]
    assert "http" not in body["htmlContent"]
    assert "http" not in body["textContent"]


def test_no_token_in_logs(caplog):
    with caplog.at_level(logging.INFO, logger="marubatsu.auth.brevo_mailer"):
        mailer = _mailer(_ok_response)
        run(
            mailer.send_password_reset(
                email="user@example.com", token="tok-secret-999"
            )
        )
    assert "tok-secret-999" not in caplog.text
    assert "reset-password?token=" not in caplog.text


def test_brevo_rejects_raises_service_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401, json={"code": "unauthorized", "message": "Key not valid"}
        )

    mailer = _mailer(handler)
    with pytest.raises(ServiceError):
        run(mailer.send_password_reset(email="user@example.com", token="tok-abc"))


def test_network_error_raises_service_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("cannot connect", request=request)

    mailer = _mailer(handler)
    with pytest.raises(ServiceError):
        run(mailer.send_password_reset(email="user@example.com", token="tok-abc"))


def test_missing_api_key_or_sender_raises():
    with pytest.raises(ValueError):
        BrevoMailer(api_key="", sender_email="gui@marubatsu.local")
    with pytest.raises(ValueError):
        BrevoMailer(api_key="xkeysib-test-key", sender_email="")
