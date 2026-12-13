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


def test_robots_allow_study_page_disallow_study_api():
    """Regression: /study (trang cong khai) duoc crawl, /study/ (API) bi chan.

    Sitemap chua /study con robots Disallow /study/ tung bi hieu nham
    la tu mau thuan; Allow /study$ khoa dung trang, khong mo API con.
    """
    with _client() as client:
        robots = client.get("/robots.txt")
        sitemap = client.get("/sitemap.xml")
    assert robots.status_code == 200
    lines = robots.text.splitlines()
    assert "Allow: /study$" in lines
    assert "Disallow: /study/" in lines
    # Allow dung trang dung truoc Disallow API con.
    assert lines.index("Allow: /study$") < lines.index("Disallow: /study/")
    assert sitemap.status_code == 200
    root = ET.fromstring(sitemap.text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text for el in root.findall(".//sm:loc", ns)]
    assert any(loc.endswith("/study") for loc in locs)
    assert not any("/study/" in loc for loc in locs)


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


def test_gioi_thieu_full_prototype_no_placeholder():
    """Regression: /gioi-thieu phai la prototype day du, khong placeholder/href#."""
    with _client() as client:
        r = client.get("/gioi-thieu")
    assert r.status_code == 200
    text = r.text
    # Thong diep 2 dong + CTA dich that
    assert "Tiếng Nhật khó" in text and "có Marubatsu" in text
    assert "Bí kíp học Marugoto" in text
    assert "Học thử ngay · Miễn phí" in text
    assert 'href="/study"' in text and 'href="/register"' in text
    # Counts dong tu database: placeholder data-count, khong so cung
    for key in ("lessons", "words", "grammar_points", "kanji",
                "written_characters", "foundations", "courses"):
        assert f'data-count="{key}"' in text, key
    assert 'id="faq"' in text
    assert "FSRS giúp ôn tập thế nào?" in text
    for stale in ("66 bài", "2.368", "2.998", "2.991", "2.984",
                  "113 điểm", "113 ngữ", "2.392", "2.393", "2.395", "985 chữ"):
        assert stale not in text
    # OG 1200x630 rieng
    assert "og-gioi-thieu-1200x630-e28658fa.png" in text
    assert 'property="og:image:width" content="1200"' in text
    assert 'property="og:image:height" content="630"' in text
    # Khong placeholder / link chet
    assert 'href="#"' not in text
    assert "sẽ được cập nhật từ dữ liệu production" not in text
    assert "mock-note" not in text and "chưa công bố" not in text


def test_sitemap_no_misleading_lastmod_changefreq_priority():
    """Regression muc 19 Marketing: 11 URL cung lastmod ngay deploy.

    lastmod cu lay mtime file HTML generated (doi moi lan deploy nen
    ca 11 trang cung mot ngay), changefreq weekly/priority ghi cung
    khong co nguon that. Sitemap chi con <loc> canonical; robots va
    danh sach 11 URL cong khai giu nguyen, khong URL tham so/rieng tu.
    """
    from app.seo import public_routes

    with _client() as client:
        r = client.get("/sitemap.xml")
        robots = client.get("/robots.txt")
    assert r.status_code == 200
    assert "<lastmod>" not in r.text
    assert "<changefreq>" not in r.text
    assert "<priority>" not in r.text
    root = ET.fromstring(r.text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = root.findall("sm:url", ns)
    locs = [u.find("sm:loc", ns).text for u in urls]
    # Moi <url> chi co dung mot the con la <loc>.
    for u in urls:
        assert [child.tag.rsplit("}", 1)[-1] for child in u] == ["loc"]
    paths = [loc.split("testserver", 1)[-1] or "/" for loc in locs]
    assert paths == public_routes()
    assert paths == [
        "/", "/study", "/grammar", "/foundations", "/lookup", "/kana",
        "/kanji", "/ranking", "/gioi-thieu", "/privacy-policy",
        "/terms-of-use",
    ]
    assert all("?" not in loc and "#" not in loc for loc in locs)
    # Canonical trong <head> tung trang khop nguyen van <loc>.
    with _client() as client:
        for route, loc in zip(paths, locs):
            page = client.get(route)
            assert page.status_code == 200, route
            assert f'<link rel="canonical" href="{loc}">' in page.text, route
            assert '<meta name="robots" content="index,follow">' in page.text
    # robots.txt khong doi: van tro dung sitemap, chan khu rieng tu.
    assert robots.status_code == 200
    assert "Allow: /study$" in robots.text
    assert "Disallow: /admin" in robots.text
    assert robots.text.rstrip().endswith("/sitemap.xml")
