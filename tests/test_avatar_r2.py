import pytest
from app.avatar_r2 import validate_webp, avatar_key, old_avatar_keys, is_own_avatar_key

def _valid_webp(total_size=12):
    data = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP"
    if total_size <= len(data):
        return data[:total_size]
    return data + b"\x00" * (total_size - len(data))

def test_validate_webp_valid():
    validate_webp(_valid_webp())
    validate_webp(_valid_webp(100))
    validate_webp(_valid_webp(2 * 1024 * 1024))

def test_validate_webp_invalid_header_and_too_short():
    with pytest.raises(ValueError):
        validate_webp(b"")
    with pytest.raises(ValueError):
        validate_webp(b"RIFF\x00\x00\x00\x00WEB")
    with pytest.raises(ValueError):
        validate_webp(b"RIFX" + b"\x00" * 4 + b"WEBP")
    with pytest.raises(ValueError):
        validate_webp(b"RIFF" + b"\x00" * 4 + b"WEBX")

def test_validate_webp_too_large():
    with pytest.raises(ValueError):
        validate_webp(_valid_webp(2 * 1024 * 1024 + 1))

def test_avatar_key():
    assert avatar_key(123, 1) == "avatars/123/1.webp"
    assert avatar_key("user-abc", 42) == "avatars/user-abc/42.webp"

def test_old_avatar_keys_multiple_versions():
    assert old_avatar_keys(7, 4) == ["avatars/7/1.webp", "avatars/7/2.webp", "avatars/7/3.webp"]
    assert old_avatar_keys(7, 2) == ["avatars/7/1.webp"]

def test_old_avatar_keys_current_version_one():
    assert old_avatar_keys(7, 1) == []

def test_is_own_avatar_key_true():
    assert is_own_avatar_key(123, "avatars/123/1.webp")
    assert is_own_avatar_key("u1", "avatars/u1/99.webp")

def test_is_own_avatar_key_false():
    assert not is_own_avatar_key(123, "avatars/124/1.webp")
    assert not is_own_avatar_key(123, "avatars/123/1.png")
    assert not is_own_avatar_key(123, "avatars/1234/1.webp")
    assert not is_own_avatar_key(1, "avatars/12/1.webp")
    assert not is_own_avatar_key(123, "avatars/123/1.webp.bak")
    assert not is_own_avatar_key(123, "other/123/1.webp")


def test_webp_too_large():
    data = b"RIFF" + b"1234" + b"WEBP" + b"x" * (2 * 1024 * 1024)
    with pytest.raises(ValueError):
        validate_webp(data)


def test_r2_put_signature_headers(monkeypatch):
    import asyncio

    from app import avatar_r2

    captured = {}

    class FakeResponse:
        status_code = 200

    class FakeClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def put(self, url, content, headers):
            captured.update(url=url, headers=headers)
            return FakeResponse()

    import httpx

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)

    class Settings:
        r2_endpoint = "https://example.r2.cloudflarestorage.com"
        r2_bucket = "avatars"
        r2_access_key_id = "test-access"
        r2_secret_access_key = "test-secret"

    asyncio.run(
        avatar_r2.r2_put(Settings(), "avatars/u/1.webp", b"RIFFxxxxWEBP")
    )
    assert captured["url"].endswith("/avatars/avatars/u/1.webp")
    assert captured["headers"]["Authorization"].startswith(
        "AWS4-HMAC-SHA256 Credential=test-access/"
    )


def test_avatar_route_methods():
    from app.routers.auth import router

    methods = set()
    for route in router.routes:
        if getattr(route, "path", "") == "/auth/me/avatar":
            methods.update(route.methods or set())
    assert {"PUT", "POST"} <= methods


def test_avatar_upload_change_delete_sequence():
    """Hồi quy QA310: tải, đổi tăng version, xóa có route DELETE."""
    import inspect

    from app.routers import auth as auth_router

    src = inspect.getsource(auth_router.upload_avatar)
    assert "avatar_url=url" in src
    assert "version = int(match.group(1)) + 1" in src
    methods = set()
    for route in auth_router.router.routes:
        if getattr(route, "path", "") == "/auth/me/avatar":
            methods.update(route.methods or set())
    assert {"PUT", "POST", "DELETE"} <= methods


def test_avatar_multipart_png_jpeg_webp_qa314():
    """Hồi quy QA314: frontend gửi FormData file PNG/JPG/WebP."""
    import inspect

    from app.avatar_r2 import detect_avatar
    from app.routers import auth as auth_router

    assert detect_avatar(b"RIFFxxxxWEBP") == ("webp", "image/webp")
    assert detect_avatar(b"\x89PNG\r\n\x1a\n") == ("png", "image/png")
    assert detect_avatar(b"\xff\xd8\xff") == ("jpg", "image/jpeg")
    src = inspect.getsource(auth_router.upload_avatar)
    assert "multipart/form-data" in src
    assert 'form.get("file")' in src


def test_avatar_formdata_not_json_stringified_qa315():
    """Hồi quy QA315: api() không JSON.stringify FormData avatar."""
    from pathlib import Path

    src = Path("frontend/assets/auth.js").read_text(encoding="utf-8")
    assert "opts.body instanceof FormData" in src
    assert "isForm ? opts.body" in src


def test_avatar_fallback_datauri_qa320():
    """Hồi quy QA320: R2 chưa cấu hình vẫn lưu avatar data URI."""
    import inspect

    from app.routers import auth as auth_router

    src = inspect.getsource(auth_router.upload_avatar)
    assert "r2_ready" in src
    assert "data:{content_type};base64," in src
