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
    assert is_own_avatar_key(123, "avatars/123/1.png")
    assert is_own_avatar_key(123, "avatars/123/1.jpg")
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

        async def request(self, method, url, content=None, headers=None):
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
    src += inspect.getsource(auth_router._upload_avatar_locked)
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


def test_auth_js_formdata_not_json_stringified():
    """Hồi quy avatar 422: khôi phục PR #320 bị deploy #331 ghi đè.

    MarubatsuAuth.api() phải nhận FormData, truyền thẳng body và không
    ép Content-Type application/json (trình duyệt tự đặt multipart
    boundary). Trước sửa: JSON.stringify(FormData) thành "{}" nên file
    không được gửi, backend 422 "Ảnh avatar phải là PNG, JPG hoặc WebP."
    """
    from pathlib import Path

    src = Path("frontend/assets/auth.js").read_text(encoding="utf-8")
    assert "opts.body instanceof FormData" in src
    assert "(isForm || isBlob) ? opts.body : JSON.stringify(opts.body)" in src
    assert "isForm ? {} : { 'Content-Type': 'application/json' }" in src


def test_auth_js_formdata_behavior_node():
    """Hành vi thật qua node: fetch nhận chính FormData, không header JSON."""
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        pytest.skip("không có node")
    script = r"""
const fs = require('fs');
const vm = require('vm');
let captured = null;
const store = {};
const sandbox = {
  console, Promise, JSON, Date, Math, Error, FormData, Blob, URL,
  localStorage: { getItem: k => store[k] ?? null, setItem: (k,v)=>{store[k]=v;}, removeItem: k=>{delete store[k];} },
  sessionStorage: { getItem: k => store[k] ?? null, setItem: (k,v)=>{store[k]=v;}, removeItem: k=>{delete store[k];} },
  fetch: (url, opts) => { captured = {url, opts}; return Promise.resolve({status:200, ok:true, json:()=>Promise.resolve({avatar_url:'x'})}); },
  location: { port:'', hostname:'localhost', protocol:'http:', host:'localhost', href:'' },
  navigator: {},
  document: { readyState:'loading', addEventListener:()=>{}, querySelectorAll:()=>[], querySelector:()=>null, getElementById:()=>null, documentElement:{classList:{add:()=>{},remove:()=>{},toggle:()=>{}}} },
  addEventListener: () => {},
  setTimeout, clearTimeout, setInterval, clearInterval,
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.top = sandbox;
sandbox.isSecureContext = true;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync('frontend/assets/auth.js','utf8'), sandbox);
const fd = new FormData();
fd.append('file', new Blob([new Uint8Array([0x89,0x50,0x4e,0x47])], {type:'image/png'}), 'a.png');
sandbox.window.MarubatsuAuth.api('/auth/me/avatar', {method:'POST', body: fd, auth:false}).then(() => {
  const okBody = captured.opts.body === fd;
  const ct = captured.opts.headers['Content-Type'];
  console.log(JSON.stringify({okBody, ct: ct ?? null, method: captured.opts.method}));
  if (!okBody || ct) process.exit(2);
}).catch(e => { console.error(e); process.exit(3); });
"""
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr + r.stdout
    assert '"okBody":true' in r.stdout
    assert '"ct":null' in r.stdout


def test_avatar_multipart_endpoint_png_jpg_webp_fake_oversize_missing(monkeypatch):
    """Multipart thật qua endpoint: PNG/JPG/WebP qua, giả mạo/>2MB/thiếu field 422."""
    import asyncio
    from types import SimpleNamespace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.routers import auth as auth_router
    from app.services.errors import ValidationError

    # R2 chưa cấu hình trong test: file hợp lệ qua detect_avatar rồi 503,
    # file sai bị 422 trước bước R2. Đó là ranh giới cần khóa.
    monkeypatch.setattr(auth_router.settings, "r2_endpoint", "", raising=False)
    monkeypatch.setattr(auth_router.settings, "r2_bucket", "", raising=False)

    app = FastAPI()

    @app.exception_handler(ValidationError)
    async def _validation_handler(request, exc):
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=422, content={"message": str(exc)})

    app.include_router(auth_router.router)
    app.dependency_overrides[auth_router.get_current_user] = lambda: SimpleNamespace(
        id="u-test", avatar_url=None
    )
    client = TestClient(app, raise_server_exceptions=False)

    cases_ok = [
        ("a.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, "image/png"),
        ("a.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 32, "image/jpeg"),
        ("a.webp", b"RIFF\x20\x00\x00\x00WEBP" + b"\x00" * 32, "image/webp"),
    ]
    for name, data, ctype in cases_ok:
        r = client.post("/auth/me/avatar", files={"file": (name, data, ctype)})
        assert r.status_code == 503, (name, r.status_code, r.text)

    # Giả mạo: đuôi .png nhưng bytes text / "{}" như lỗi FormData cũ.
    for data in (b"{}", b"hello text", b"GIF89a" + b"\x00" * 32):
        r = client.post("/auth/me/avatar", files={"file": ("a.png", data, "image/png")})
        assert r.status_code == 422, (data[:8], r.status_code, r.text)

    # Quá 2MB dù magic bytes PNG đúng.
    big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024)
    r = client.post("/auth/me/avatar", files={"file": ("a.png", big, "image/png")})
    assert r.status_code == 422, (r.status_code, r.text)

    # Thiếu field file.
    r = client.post("/auth/me/avatar", files={"other": ("a.png", cases_ok[0][1], "image/png")})
    assert r.status_code == 422, (r.status_code, r.text)


def test_r2_object_url_endpoint_kem_bucket_khong_noi_hai_lan():
    """Hồi quy live Gói A: endpoint kèm bucket -> R2 400, avatar 503."""
    from types import SimpleNamespace

    from app.avatar_r2 import r2_object_url

    settings = SimpleNamespace(
        r2_endpoint="https://acct.r2.cloudflarestorage.com/marubatsu-avatars/",
        r2_bucket="marubatsu-avatars",
    )
    assert r2_object_url(settings, "avatars/u/1.png") == (
        "https://acct.r2.cloudflarestorage.com"
        "/marubatsu-avatars/avatars/u/1.png"
    )
    settings.r2_endpoint = "https://acct.r2.cloudflarestorage.com"
    assert r2_object_url(settings, "avatars/u/1.png") == (
        "https://acct.r2.cloudflarestorage.com"
        "/marubatsu-avatars/avatars/u/1.png"
    )


def test_avatar_frontend_hien_message_server():
    from pathlib import Path

    src = Path("frontend/src/content/profile/index.html").read_text()
    assert "err && err.message" in src


def test_r2_put_400_log_xml_code_message_khong_secret(monkeypatch):
    """Hồi quy sau PR371: R2 vẫn 400, log phải có XML Code đã lọc."""
    import asyncio
    from types import SimpleNamespace

    import httpx

    from app import avatar_r2

    class FakeResponse:
        status_code = 400
        content = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b"<Error><Code>InvalidAccessKeyId</Code>"
            b"<Message>The access key test-secret does not exist.\n</Message>"
            b"</Error>"
        )
        text = content.decode()

    class FakeClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def request(self, method, url, content=None, headers=None):
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    settings = SimpleNamespace(
        r2_endpoint=" https://acct.r2.cloudflarestorage.com/marubatsu-avatars ",
        r2_bucket=" marubatsu-avatars ",
        r2_access_key_id=" test-access ",
        r2_secret_access_key=" test-secret ",
    )
    with pytest.raises(avatar_r2.R2Error) as err:
        asyncio.run(avatar_r2.r2_put(settings, "avatars/u/1.png", b"x", "image/png"))
    assert err.value.code == "r2_status_400:InvalidAccessKeyId"
    assert err.value.xml_code == "InvalidAccessKeyId"
    assert "test-secret" not in err.value.r2_message
    assert "[redacted]" in err.value.r2_message
    assert "\n" not in err.value.r2_message


def test_r2_env_thua_khoang_trang_van_ky_dung(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    import httpx

    from app import avatar_r2

    captured = {}

    class FakeResponse:
        status_code = 200
        content = b""
        text = ""

    class FakeClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def request(self, method, url, content=None, headers=None):
            captured.update(url=url, headers=headers)
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    settings = SimpleNamespace(
        r2_endpoint=" https://acct.r2.cloudflarestorage.com/ ",
        r2_bucket=" marubatsu-avatars ",
        r2_access_key_id=" test-access ",
        r2_secret_access_key=" test-secret ",
    )
    asyncio.run(avatar_r2.r2_put(settings, "avatars/u/1.png", b"x", "image/png"))
    assert captured["url"] == (
        "https://acct.r2.cloudflarestorage.com/marubatsu-avatars/avatars/u/1.png"
    )
    assert "Credential=test-access/" in captured["headers"]["Authorization"]
    assert " test-access " not in captured["headers"]["Authorization"]


def test_parse_r2_error_body_hong_va_config_strip():
    from app.avatar_r2 import parse_r2_error
    from app.config import Settings

    assert parse_r2_error(b"not xml") == ("", "")
    assert parse_r2_error(
        b"<Error><Code>NoSuchBucket</Code><Message>no bucket</Message></Error>"
    ) == ("NoSuchBucket", "no bucket")
    s = Settings(
        r2_endpoint=" https://acct.example ",
        r2_bucket=" bucket ",
        r2_access_key_id=" key ",
        r2_secret_access_key=" secret ",
        r2_public_url=" https://pub.example ",
    )
    assert s.r2_endpoint == "https://acct.example"
    assert s.r2_bucket == "bucket"
    assert s.r2_access_key_id == "key"
    assert s.r2_secret_access_key == "secret"
    assert s.r2_public_url == "https://pub.example"
