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
def _json_ld(tags: str):
    import json
    import re

    m = re.search(r'application/ld\+json">(.*?)</script>', tags)
    assert m, "thieu JSON-LD"
    return json.loads(m.group(1))


_COUNTS = dict(courses=6, lessons=108, words=4279, occurrences=7828,
               grammar_points=320, kanji=891, foundations=15,
               written_characters=1070)


def test_og_twitter_large_image_all_public_pages():
    """Regression muc 14: 10/11 trang og:image icon 128px thieu
    width/height/alt, Twitter chi card=summary."""
    from app.seo import public_routes, seo_head_tags

    routes = public_routes()
    assert len(routes) == 11
    for route in routes:
        tags = seo_head_tags(route, counts=_COUNTS).decode()
        assert "og-gioi-thieu-1200x630-e28658fa.png" in tags, route
        assert "icon-marubatsu-128.png" not in tags, route
        assert 'property="og:image:width" content="1200"' in tags, route
        assert 'property="og:image:height" content="630"' in tags, route
        assert 'property="og:image:alt" content="' in tags, route
        assert 'name="twitter:card" content="summary_large_image"' in tags, route
        for name in ("twitter:title", "twitter:description",
                     "twitter:image", "twitter:image:alt"):
            assert f'name="{name}" content="' in tags, (route, name)
        # Counts khong ghi cung ngoai /gioi-thieu (meta/alt/JSON-LD).
        if route != "/gioi-thieu":
            assert "4.279" not in tags, route


def test_og_image_file_is_1200x630():
    from pathlib import Path

    from app.frontend import get_frontend_root

    root = get_frontend_root()
    assert root is not None
    data = (Path(root) / "assets/img/og-gioi-thieu-1200x630-e28658fa.png").read_bytes()
    # PNG IHDR: width/height big-endian tai offset 16/20.
    assert int.from_bytes(data[16:20], "big") == 1200
    assert int.from_bytes(data[20:24], "big") == 630


def test_json_ld_website_fixed_webpage_per_route():
    """WebSite url co dinh trang chu; WebPage theo tung URL."""
    from app.seo import base_url, public_routes, seo_head_tags

    base = base_url()
    for route in public_routes():
        graph = _json_ld(seo_head_tags(route, counts=_COUNTS).decode())["@graph"]
        by_type = {node["@type"]: node for node in graph}
        assert by_type["WebSite"]["url"] == base + "/", route
        canonical = base + ("/" if route == "/" else route)
        assert by_type["WebPage"]["url"] == canonical, route
        assert by_type["WebPage"]["isPartOf"]["@id"] == base + "/#website"
        assert ("FAQPage" in by_type) == (route == "/gioi-thieu"), route


def test_json_ld_faq_matches_visible_faq_counts_dynamic():
    """FAQPage chi dung FAQ co san tren /gioi-thieu; counts dong,
    thieu counts thi khong phat so cu/ghi cung."""
    from app.seo import GIOI_THIEU_FAQ, seo_head_tags

    with _client() as client:
        page = client.get("/gioi-thieu").text
    graph = _json_ld(seo_head_tags("/gioi-thieu", counts=_COUNTS).decode())["@graph"]
    faq = next(n for n in graph if n["@type"] == "FAQPage")
    assert len(faq["mainEntity"]) == len(GIOI_THIEU_FAQ) == 7
    for entity, (question, _answer) in zip(faq["mainEntity"], GIOI_THIEU_FAQ):
        assert entity["name"] == question
        # Cau hoi phai hien thi nguyen van tren trang.
        assert question in page
    curriculum = faq["mainEntity"][4]["acceptedAnswer"]["text"]
    assert "108 bài" in curriculum and "4.279 từ vựng" in curriculum
    # Counts doi -> JSON-LD doi theo, khong ghi cung.
    changed = dict(_COUNTS, lessons=109, words=4300)
    graph2 = _json_ld(seo_head_tags("/gioi-thieu", counts=changed).decode())["@graph"]
    faq2 = next(n for n in graph2 if n["@type"] == "FAQPage")
    assert "109 bài" in faq2["mainEntity"][4]["acceptedAnswer"]["text"]
    # Thieu counts: khong so lieu cu.
    graph3 = _json_ld(seo_head_tags("/gioi-thieu").decode())["@graph"]
    faq3 = next(n for n in graph3 if n["@type"] == "FAQPage")
    assert "4.279" not in faq3["mainEntity"][4]["acceptedAnswer"]["text"]
def test_theme_color_apple_touch_and_favicon_ico():
    """Regression mục 16: head 11 URL sitemap + /favicon.ico không 404."""
    import struct
    from pathlib import Path

    urls = ["/", "/study", "/grammar", "/foundations", "/lookup", "/kana",
            "/kanji", "/ranking", "/gioi-thieu", "/privacy-policy",
            "/terms-of-use"]
    with _client() as client:
        for url in urls:
            r = client.get(url)
            assert r.status_code == 200, url
            assert ('<meta name="theme-color" media="(prefers-color-scheme: light)" '
                    'content="#F8F9FA">') in r.text, url
            assert ('<meta name="theme-color" media="(prefers-color-scheme: dark)" '
                    'content="#0F0F0F">') in r.text, url
            assert ('<link rel="apple-touch-icon" sizes="180x180" '
                    'href="assets/img/apple-touch-icon.png">') in r.text, url
            assert '<link rel="manifest" href="manifest.webmanifest">' in r.text, url
            assert 'rel="alternate" hreflang=' not in r.text, url
        favicon = client.get("/favicon.ico")
        apple = client.get("/assets/img/apple-touch-icon.png")
    assert favicon.status_code == 200
    assert favicon.content[:4] == b"\x00\x00\x01\x00"
    assert "icon" in favicon.headers["content-type"]
    assert apple.status_code == 200
    assert apple.headers["content-type"].startswith("image/png")
    # PNG IHDR width/height đúng chuẩn apple-touch-icon 180x180.
    assert struct.unpack(">II", apple.content[16:24]) == (180, 180)
    root = Path(__file__).resolve().parent.parent / "frontend"
    assert (root / "favicon.ico").is_file()
    assert (root / "assets/img/apple-touch-icon.png").is_file()
