"""Regression: URL trang co gach cheo cuoi -> 301 ve canonical khong gach.

Loi goc (Marketing kiem live 14/12/2026 muc 16): 10 URL con trong
sitemap dang /study/ ... /terms-of-use/ tra 200 truc tiep thay vi 301
ve ban canonical khong gach cheo (canonical trong HTML da dung nen
rui ro trung thap, chi ton crawl). Nguyen nhan: catch-all frontend
cat gach cheo cuoi roi phuc vu trang luon.

Chuan dung: trang co gach cheo cuoi 301 mot buoc ve canonical, giu
nguyen query string; route cu/.html cung 301 mot buoc giu query;
API/asset/content-only/sw.js khong bi chuyen huong trang (asset co
gach cheo cuoi la 404, khong phuc vu file); URL khong ton tai van
404 noindex; POST khong bi 301 trang.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"

# 10 URL con trong sitemap (Marketing muc 16) + cac trang con lai.
PAGE_ROUTES = [
    "/study",
    "/grammar",
    "/foundations",
    "/lookup",
    "/kana",
    "/kanji",
    "/ranking",
    "/gioi-thieu",
    "/privacy-policy",
    "/terms-of-use",
    "/add-words",
    "/chatbot",
    "/login",
    "/register",
    "/forgot-password",
    "/reset-password",
    "/verify-email",
    "/profile",
    "/admin",
]


@pytest.fixture(scope="module")
def client():
    from app.frontend import create_frontend_router

    app = FastAPI()

    # API gia dang ky TRUOC frontend nhu app.main: duong API khong duoc
    # bi catch-all trang nuot/chuyen huong.
    @app.get("/sync/version")
    async def _version():
        return {"ok": True}

    @app.post("/sync/push")
    async def _push():
        return {"ok": True}

    app.include_router(create_frontend_router(FRONTEND))
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def test_page_trailing_slash_301_to_canonical(client):
    for route in PAGE_ROUTES:
        r = client.get(route + "/", follow_redirects=False)
        assert r.status_code == 301, route
        assert r.headers["location"] == route, route


def test_page_trailing_slash_preserves_query(client):
    cases = [
        ("/study/?q=abc&x=1", "/study?q=abc&x=1"),
        ("/lookup/?q=%E6%97%A5", "/lookup?q=%E6%97%A5"),
        ("/terms-of-use/?utm_source=google", "/terms-of-use?utm_source=google"),
        ("/study//?q=abc", "/study?q=abc"),
    ]
    for path, target in cases:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 301, path
        assert r.headers["location"] == target, path


def test_old_and_html_routes_one_hop_preserve_query(client):
    cases = [
        ("/ngu-phap/", "/grammar"),
        ("/ngu-phap/?q=abc", "/grammar?q=abc"),
        ("/ngu-phap?q=abc", "/grammar?q=abc"),
        ("/index/", "/study"),
        ("/index?q=abc", "/study?q=abc"),
        ("/home/", "/"),
        ("/home?q=abc", "/?q=abc"),
        ("/index.html/", "/study"),
        ("/index.html?q=abc", "/study?q=abc"),
        ("/ngu-phap.html/?q=abc", "/grammar?q=abc"),
    ]
    for path, target in cases:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 301, path
        assert r.headers["location"] == target, path


def test_canonical_pages_still_200(client):
    for route in ["/", "/study", "/terms-of-use"]:
        r = client.get(route, follow_redirects=False)
        assert r.status_code == 200, route
        assert "text/html" in r.headers["content-type"], route


def test_unknown_trailing_slash_still_404_noindex(client):
    r = client.get("/khong-ton-tai-xyz123/", follow_redirects=False)
    assert r.status_code == 404
    assert "location" not in r.headers
    assert "noindex" in r.text


def test_api_and_assets_not_page_redirected(client):
    # API that (dang ky truoc frontend) van chay binh thuong.
    r = client.get("/sync/version", follow_redirects=False)
    assert r.status_code == 200
    r = client.post("/sync/push", follow_redirects=False)
    assert r.status_code == 200
    # POST vao URL trang co gach cheo khong bi 301 trang.
    r = client.post("/study/", follow_redirects=False)
    assert r.status_code != 301
    # Asset that van 200; asset/content-only/sw.js co gach cheo cuoi
    # khong phuc vu file va khong 301 ve trang.
    r = client.get("/assets/app.css", follow_redirects=False)
    assert r.status_code == 200
    for path in ["/assets/app.css/", "/sw.js/", "/content-only/study.html/"]:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 404, path
        assert "location" not in r.headers, path
    # Duong API la co gach cheo: 404 JSON, khong trang 404 HTML/301.
    r = client.get("/catalog/khong-co/", follow_redirects=False)
    assert r.status_code == 404
    assert "location" not in r.headers
