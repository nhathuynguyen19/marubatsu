"""Regression: bien the .html cua route sach -> 301 mot buoc ve canonical.

Loi goc (Marketing kiem live 14/12/2026 muc 20): 8 bien the .html
(/study.html, /grammar.html, /foundations.html, /lookup.html,
/kana.html, /ranking.html, /privacy-policy.html, /terms-of-use.html)
tra 404 thay vi 301 ve trang canonical, vi FILE_TO_ROUTE chi anh xa
ten file tren dia (index.html, ngu-phap.html...) chu khong anh xa
route sach + ".html". Gach cheo doi (//study, /study//) tren live
cung tra 200/404 thay vi 301 ve canonical.

Chuan dung: moi route sach + ".html" 301 mot buoc ve route sach, giu
nguyen query string; gach cheo doi/cuoi cua trang 301 mot buoc ve
canonical; khong dung API/asset/POST; URL khong ton tai van 404
noindex.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"

# 8 bien the .html Marketing muc 20 bao 404 tren live.
HTML_VARIANTS = [
    ("/study.html", "/study"),
    ("/grammar.html", "/grammar"),
    ("/foundations.html", "/foundations"),
    ("/lookup.html", "/lookup"),
    ("/kana.html", "/kana"),
    ("/ranking.html", "/ranking"),
    ("/privacy-policy.html", "/privacy-policy"),
    ("/terms-of-use.html", "/terms-of-use"),
]


@pytest.fixture(scope="module")
def client():
    from app.frontend import create_frontend_router

    app = FastAPI()

    @app.get("/sync/version")
    async def _version():
        return {"ok": True}

    @app.post("/sync/push")
    async def _push():
        return {"ok": True}

    app.include_router(create_frontend_router(FRONTEND))
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def test_html_variants_301_to_canonical(client):
    for path, target in HTML_VARIANTS:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 301, path
        assert r.headers["location"] == target, path


def test_html_variants_preserve_query(client):
    cases = [
        ("/study.html?q=abc&x=1", "/study?q=abc&x=1"),
        ("/lookup.html?q=%E6%97%A5", "/lookup?q=%E6%97%A5"),
        ("/terms-of-use.html?utm_source=google", "/terms-of-use?utm_source=google"),
        ("/ranking.html?period=week", "/ranking?period=week"),
    ]
    for path, target in cases:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 301, path
        assert r.headers["location"] == target, path


def test_html_variants_trailing_and_double_slash_one_hop(client):
    cases = [
        ("/study.html/", "/study"),
        ("/study.html//?q=abc", "/study?q=abc"),
        ("/study//", "/study"),
        ("/terms-of-use//?q=abc", "/terms-of-use?q=abc"),
    ]
    for path, target in cases:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 301, path
        assert r.headers["location"] == target, path


def test_leading_double_slash_raw_asgi_one_hop():
    # httpx chuan hoa "//study" thanh host truoc khi toi app, nen goi
    # ASGI tho nhu uvicorn nhan duong dan goc tu request line.
    import asyncio

    from app.frontend import create_frontend_router

    app = FastAPI()
    app.include_router(create_frontend_router(FRONTEND))

    async def call(path: str, query: bytes = b""):
        messages = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(message):
            messages.append(message)

        scope = {
            "type": "http",
            "method": "GET",
            "path": path,
            "raw_path": path.encode(),
            "query_string": query,
            "headers": [],
            "scheme": "http",
            "server": ("test", 80),
            "client": ("test", 1234),
        }
        await app(scope, receive, send)
        start = next(m for m in messages if m["type"] == "http.response.start")
        headers = {k.decode(): v.decode() for k, v in start["headers"]}
        return start["status"], headers.get("location")

    cases = [
        ("//study", b"", "/study"),
        ("//study", b"q=abc", "/study?q=abc"),
        ("//terms-of-use.html", b"", "/terms-of-use"),
    ]
    for path, query, target in cases:
        status, location = asyncio.run(call(path, query))
        assert status == 301, path
        assert location == target, path


def test_existing_html_file_routes_still_one_hop(client):
    cases = [
        ("/index.html", "/study"),
        ("/home.html", "/"),
        ("/ngu-phap.html?q=abc", "/grammar?q=abc"),
        ("/kanji.html", "/kanji"),
    ]
    for path, target in cases:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 301, path
        assert r.headers["location"] == target, path


def test_unknown_html_still_404_noindex(client):
    for path in ["/khong-ton-tai-xyz123.html", "/khong-ton-tai-xyz123"]:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 404, path
        assert "location" not in r.headers, path
        assert "noindex" in r.text, path


def test_api_assets_post_not_page_redirected(client):
    r = client.get("/sync/version", follow_redirects=False)
    assert r.status_code == 200
    r = client.post("/sync/push", follow_redirects=False)
    assert r.status_code == 200
    r = client.post("/study.html", follow_redirects=False)
    assert r.status_code != 301
    r = client.get("/assets/app.css", follow_redirects=False)
    assert r.status_code == 200
    for path in ["/assets/app.css/", "/sw.js/", "/content-only/study.html/"]:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 404, path
        assert "location" not in r.headers, path
    r = client.get("/catalog/khong-co.html", follow_redirects=False)
    assert r.status_code == 404
    assert "location" not in r.headers
