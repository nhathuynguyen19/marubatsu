"""A115 regression: fake token must be 401, never 500.

Exact sequence from A113 full discovery: an earlier test imports the
app while SECRET_KEY is still the short dev default, freezing the
settings singleton; a later fake-token request then constructed
DefaultAuthService, whose constructor raised ValueError on the short
secret, surfacing as HTTP 500 instead of the 401 auth contract.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError


def test_fake_token_401_even_with_short_secret(monkeypatch):
    from app.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "secret_key", "short")
    with TestClient(app, raise_server_exceptions=False) as client:
        r = client.get(
            "/chatbot/prompt",
            headers={"Authorization": "Bearer fake.token.value"},
        )
    assert r.status_code == 401, r.status_code
    assert "detail" not in r.json()


def test_production_settings_require_strong_secret():
    from app.config import Settings

    with pytest.raises(ValidationError):
        Settings(app_env="production", secret_key="short")
    ok = Settings(
        app_env="production",
        secret_key="x" * 32,
    )
    assert ok.app_env == "production"


def test_decode_claims_roundtrip_without_auth_service():
    from app.services.auth import (
        create_access_token,
        decode_access_token_claims,
    )

    user_id = uuid4()
    now = datetime.now(timezone.utc)
    token = create_access_token(
        user_id=user_id,
        role="user",
        secret_key="s" * 32,
        expires_at=now + timedelta(minutes=60),
        issued_at=now,
    )
    claims = decode_access_token_claims(token=token, secret_key="s" * 32)
    assert claims.user_id == user_id
    assert claims.roles == ["user"]
