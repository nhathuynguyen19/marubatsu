"""REFRESH_TOKEN_EXPIRE_DAYS nối code, mặc định 7, đổi env đổi hạn."""

from app.config import Settings
from app.services.auth import REFRESH_TOKEN_EXPIRE_DAYS


def test_refresh_expire_default_7_and_env(monkeypatch):
    assert REFRESH_TOKEN_EXPIRE_DAYS == 7
    assert Settings().refresh_token_expire_days == 7
    monkeypatch.setenv("REFRESH_TOKEN_EXPIRE_DAYS", "30")
    assert Settings().refresh_token_expire_days == 30
