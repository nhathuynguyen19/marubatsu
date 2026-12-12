"""Test SEO crawler: robots/sitemap/meta/canonical/verify/IndexNow."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from tests.test_static_frontend import _app


def _client():
    from fastapi.testclient import TestClient

    return TestClient(_app(), raise_server_exceptions=False)


def test_robots_txt():
    with _client() as client:
        r = client.get("/robots.txt")
    assert r.status_code == 200
    assert "User-agent: *" in r.text
    assert "Disallow: /api/" in r.text
    assert "Disallow: /admin" in r.text
    assert "Sitemap: " in r.text and r.text.rstrip().endswith("/sitemap.xml")


def test_sitemap_xml_public_pages_only():
    with _client() as client:
        r = client.get("/sitemap.xml")
    assert r.status_code == 200
    assert "xml" in r.headers["content-type"]
    root = ET.fromstring(r.text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text for el in root.findall(".//sm:loc", ns)]
    assert any(loc.endswith("/grammar") for loc in locs)
    assert any(loc.endswith("/kana") for loc in locs)
    assert not any("/login" in loc or "/admin" in loc for loc in locs)


def test_meta_canonical_og_on_public_page():
    with _client() as client:
        r = client.get("/grammar")
    assert r.status_code == 200
    assert '<meta name="description"' in r.text
    assert '<meta name="robots" content="index,follow">' in r.text
    assert 'rel="canonical"' in r.text and "/grammar" in r.text
    assert 'property="og:title"' in r.text
    assert 'property="og:url"' in r.text


def test_noindex_on_private_page():
    with _client() as client:
        r = client.get("/login")
    assert r.status_code == 200
    assert '<meta name="robots" content="noindex,nofollow">' in r.text
    assert 'rel="canonical"' not in r.text


def test_verify_meta_and_indexnow_key(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "google_site_verification", "google-token-123")
    monkeypatch.setattr(settings, "bing_site_verification", "bing-token-456")
    monkeypatch.setattr(settings, "indexnow_key", "abcd1234efgh5678")
    with _client() as client:
        r = client.get("/")
        assert 'name="google-site-verification" content="google-token-123"' in r.text
        assert 'name="msvalidate.01" content="bing-token-456"' in r.text
        r = client.get("/abcd1234efgh5678.txt")
        assert r.status_code == 200
        assert r.text == "abcd1234efgh5678"
        r = client.get("/khong-phai-khoa.txt")
        assert r.status_code == 404


def test_gioi_thieu_route_seo():
    from app.frontend import ROUTES
    from app.seo import PUBLIC_PAGES, seo_head_tags

    assert ROUTES["/gioi-thieu"] == "gioi-thieu.html"
    assert "/gioi-thieu" in PUBLIC_PAGES
    tags = seo_head_tags("/gioi-thieu").decode()
    assert 'rel="canonical"' in tags
    assert "application/ld+json" in tags
    assert "og:title" in tags


def test_gioi_thieu_no_placeholder_real_counts():
    from pathlib import Path

    src = Path(
        "frontend/src/content/gioi-thieu/index.html"
    ).read_text(encoding="utf-8")
    assert "sẽ được cập nhật" not in src
    for value in ("2.368", "891", "1.039", "113"):
        assert value in src
    assert "Câu hỏi thường gặp" in src
    assert 'href="/study"' in src
