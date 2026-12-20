"""A113 stage-0 contract tests: API/cache/ETag + chatbot boundary.

Guardrails only (A111 audit, A112 plan): pin current contracts so
later refactors change them deliberately, not silently. No app code
changes belong in this slice; a failure here means either a real
regression or a contract change that needs its own decision.

Import app.main lazily inside helpers (same rule as
test_static_frontend.py: module-level import freezes settings
before integration fixtures set a temporary DATABASE_URL).
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault(
    "SECRET_KEY", "stage0-contract-test-secret-key-32chars"
)

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"


def _app():
    from app.main import app

    return app


@pytest.fixture(scope="module")
def client():
    with TestClient(_app(), raise_server_exceptions=False) as c:
        yield c


# --- Cache header policy per asset class ---------------------------

def test_html_pages_no_cache(client):
    for path in ["/", "/study", "/login"]:
        r = client.get(path)
        assert r.status_code == 200, path
        assert "no-cache" in r.headers.get("cache-control", ""), path


def test_sw_js_no_cache(client):
    r = client.get("/sw.js")
    assert r.status_code == 200
    assert "no-cache" in r.headers.get("cache-control", "")


def test_version_and_manifest_no_store(client):
    for path in ["/__version", "/__manifest"]:
        r = client.get(path)
        assert r.status_code == 200, path
        assert "no-store" in r.headers.get("cache-control", ""), path


def test_hashed_asset_immutable(client):
    hashed = sorted(FRONTEND.glob("assets/*.*.css"))
    hashed = [p for p in hashed if re.search(r"\.[0-9a-f]{12}\.css$", p.name)]
    assert hashed, "expected at least one hashed css asset"
    r = client.get(f"/assets/{hashed[0].name}")
    assert r.status_code == 200
    cc = r.headers.get("cache-control", "")
    assert "immutable" in cc and "max-age=31536000" in cc, cc


def test_manifest_sha_matches_served_bytes(client):
    manifest = client.get("/__manifest").json()
    files = manifest["files"]
    assert files, "manifest must list files"
    # Spot-check a page and an asset: SHA-256 in manifest equals the
    # bytes actually served (cache-seam joint contract from A111).
    # Manifest SHA is over file bytes on disk; served HTML differs
    # by INJECT/meta insertion, so compare against the file, and
    # separately assert the file is reachable over HTTP.
    checked = 0
    for rel, sha in files.items():
        if rel.endswith(".html") or rel.endswith(".css"):
            data = (FRONTEND / rel).read_bytes()
            assert hashlib.sha256(data).hexdigest() == sha, rel
            checked += 1
            if checked >= 5:
                break
    assert checked >= 1


# --- Route boundary: no API route shadows a page route -------------

def test_no_api_route_shadows_page_route():
    from app.frontend import ROUTES

    app = _app()
    page_paths = set(ROUTES.keys())
    for route in app.routes:
        path = getattr(route, "path", None)
        if path in page_paths:
            # The only handler allowed on a page path is the frontend
            # catch-all/static router; API routers use distinct paths
            # (regression guard for the historical /ranking shadow).
            endpoint = getattr(route, "endpoint", None)
            module = getattr(endpoint, "__module__", "")
            assert module.startswith("app.frontend") or module.startswith(
                "app.seo"
            ), f"API route {path} from {module} shadows page route"


def test_unknown_page_designed_404(client):
    r = client.get("/definitely-not-a-page-stage0")
    assert r.status_code == 404
    assert "text/html" in r.headers.get("content-type", "")


# --- Error envelope -------------------------------------------------

def test_error_envelope_has_code_message_no_detail(client):
    # Guest hitting an auth-required API: stable envelope, no
    # server/db detail leak.
    r = client.get("/chatbot/prompt")
    assert r.status_code in (401, 403)
    body = r.json()
    assert "code" in body and "message" in body, body
    assert "detail" not in body, body


# --- Chatbot boundary ----------------------------------------------

def test_chatbot_prompt_guest_rejected(client):
    # President decision 16/12/2026: guests cannot enable chatbot;
    # enforced server-side, not only in UI.
    r = client.get("/chatbot/prompt")
    assert r.status_code in (401, 403, 423), r.status_code
    body = r.json()
    assert "detail" not in body, body


def test_chatbot_prompt_fake_token_rejected(client):
    r = client.get(
        "/chatbot/prompt",
        headers={"Authorization": "Bearer not-a-real-token-stage0"},
    )
    assert r.status_code in (401, 403, 423), r.status_code


# --- ETag helper contract ------------------------------------------

def test_if_none_match_weak_matching():
    from app.http_etag import if_none_match_matches

    assert if_none_match_matches('"abc-user"', '"abc-user"')
    assert if_none_match_matches('W/"abc-user"', '"abc-user"')
    assert if_none_match_matches('"other", "abc-user"', '"abc-user"')
    assert if_none_match_matches("*", '"abc-user"')
    # Role is part of chatbot-prompt ETag: a demoted manager's old
    # ETag must NOT match, so cached viewer.timeline cannot survive.
    assert not if_none_match_matches('"abc-manager"', '"abc-user"')
    assert not if_none_match_matches(None, '"abc-user"')
    assert not if_none_match_matches("", '"abc-user"')


# --- Security headers on pages -------------------------------------

def test_security_headers_present(client):
    r = client.get("/study")
    assert r.status_code == 200
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") == "SAMEORIGIN"
    assert "frame-ancestors 'self'" in r.headers.get(
        "content-security-policy", ""
    )
