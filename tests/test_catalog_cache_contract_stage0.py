"""A113 stage-0 contract tests: catalog/cache boundaries (tests only).

Pins current behavior so the refactor stages change it deliberately:
- Cache-Control matrix (security_headers.cache_control_for) for API
  prefixes, hashed assets, plain static, HTML/root, unknown paths.
- SecurityHeadersMiddleware never overrides a handler-set
  Cache-Control (exact sequence: /sync/version sets public max-age=30
  while the /sync prefix default is no-store).
- /__manifest SHA-256 entries match the bytes on disk, and manifest
  version equals /__version (joint-bump seam for deploy detection).
- Chatbot prompt ETag differs by role: a role change invalidates the
  cached ETag (200, not 304).
- /sync/version shape: catalog_version + 8 groups (version,count),
  catalog_version is the max group version (watermark rule).

No app code changes in this slice; bugs exposed here become separate
bug tasks per A113 scope.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"


def test_cache_control_for_matrix():
    from app.security_headers import cache_control_for

    for prefix in ("/auth", "/sync", "/catalog", "/feedback",
                   "/ranking", "/admin", "/study", "/kho"):
        assert cache_control_for(prefix + "/x") == "no-store", prefix
    # API prefix wins even over a hashed-asset-looking suffix.
    assert cache_control_for("/catalog/app.1234abcd.js") == "no-store"
    assert cache_control_for("/assets/app.1234abcd.js") == (
        "public, max-age=31536000, immutable")
    assert cache_control_for("/assets/app-1234abcd.css") == (
        "public, max-age=31536000, immutable")
    assert cache_control_for("/assets/app.js") == "public, max-age=86400"
    assert cache_control_for("/assets/logo.png") == "public, max-age=86400"
    assert cache_control_for("/index.html") == "no-cache"
    assert cache_control_for("/") == "no-cache"
    assert cache_control_for("/announcements") is None
    assert cache_control_for("/chatbot/prompt") is None


def test_middleware_never_overrides_handler_cache_control():
    from app.security_headers import SecurityHeadersMiddleware

    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)

    @app.get("/sync/version")
    async def version():
        return JSONResponse(
            {}, headers={"Cache-Control": "public, max-age=30"})

    @app.get("/catalog/full")
    async def full():
        return JSONResponse({})

    client = TestClient(app)
    r = client.get("/sync/version")
    assert r.headers["cache-control"] == "public, max-age=30"
    r = client.get("/catalog/full")
    assert r.headers["cache-control"] == "no-store"


def test_manifest_hashes_match_disk_and_version_joint():
    import json

    from app.frontend import build_manifest

    manifest = build_manifest(FRONTEND)
    # Joint-bump: version is the hash of the whole files map, so any
    # file change moves version and its entry together.
    expect = hashlib.sha256(
        json.dumps(manifest["files"], sort_keys=True).encode()
    ).hexdigest()
    assert manifest["version"] == expect
    assert manifest["files"], "manifest must not be empty"
    for rel in ("index.html", "home.html"):
        assert rel in manifest["files"], rel
        digest = hashlib.sha256(
            (FRONTEND / rel).read_bytes()).hexdigest()
        assert manifest["files"][rel] == digest, rel


def test_chatbot_prompt_etag_role_change_invalidates(monkeypatch):
    from app.db import get_session
    from app.routers import chatbot_prompt as router_mod
    from app.routers.deps import get_current_user_fresh

    async def fake_payload(session):
        return {"sha256": "abc123", "content": "prompt"}

    monkeypatch.setattr(router_mod.svc, "get_active_payload", fake_payload)

    def client_for(role):
        app = FastAPI()
        app.include_router(router_mod.router)
        app.dependency_overrides[get_session] = lambda: None

        class U:
            is_deleted = False
            is_activated = True

        U.role = role
        app.dependency_overrides[get_current_user_fresh] = lambda: U()
        return TestClient(app)

    user = client_for("user")
    first = user.get("/chatbot/prompt")
    assert first.status_code == 200
    user_etag = first.headers["etag"]
    assert user.get(
        "/chatbot/prompt",
        headers={"If-None-Match": user_etag}).status_code == 304

    # Exact sequence: same person promoted to admin, client revalidates
    # with the old user ETag -> must get 200 with a different ETag.
    admin = client_for("admin")
    promoted = admin.get(
        "/chatbot/prompt", headers={"If-None-Match": user_etag})
    assert promoted.status_code == 200
    assert promoted.headers["etag"] != user_etag
    assert promoted.headers["cache-control"] == (
        "private, max-age=0, must-revalidate")


def test_sync_version_shape_and_watermark():
    from app.main import app
    from app.routers import deps as deps_mod
    from tests.world import seed_basic

    w = seed_basic()
    app.dependency_overrides[deps_mod.get_sync_service] = lambda: w.sync
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/sync/version")
            assert r.status_code == 200, r.text
            assert r.headers.get("cache-control") == "public, max-age=30"
            body = r.json()
    finally:
        app.dependency_overrides.pop(deps_mod.get_sync_service, None)

    groups = ("courses", "lessons", "words", "occurrences",
              "grammar_points", "kanji", "foundations",
              "written_characters")
    for name in groups:
        assert set(body[name]) == {"version", "count"}, name
        assert isinstance(body[name]["count"], int), name
    versions = [body[name]["version"] for name in groups
                if body[name]["version"]]
    if versions:
        assert body["catalog_version"] == max(versions)
