"""Regression: thu tu heading + heading rong + ten truy cap logo.

Marketing kiem live 14/12/2026 (muc 15): h2 "Gop y / Bao loi" cua hop
gop y dung chung dung truoc h1 o 10/11 trang sitemap; /study co h3 rong,
/grammar va /foundations moi trang 1 h2 rong cho JS; lien ket logo can
aria-label ro. Sua khong doi giao dien nhin thay: tieu de hop gop y la
the khong-heading giu nguyen class, heading modal/tour co chu mac dinh
(JS ghi de khi mo), logo sidebar co aria-label "Ve trang chu".
"""

from __future__ import annotations

import re

from tests.test_static_frontend import _app

SITEMAP_PATHS = [
    "/",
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
]

_HEADING_RE = re.compile(r"<(h[1-6])\b[^>]*>(.*?)</\1>", re.S | re.I)
_TAG_RE = re.compile(r"<[^>]+>")


def _client():
    from fastapi.testclient import TestClient

    return TestClient(_app(), raise_server_exceptions=False)


def _headings(html: str):
    out = []
    for tag, inner in _HEADING_RE.findall(html):
        text = _TAG_RE.sub("", inner).strip()
        out.append((tag.lower(), text))
    return out


def test_first_heading_is_h1_and_no_empty_heading_on_sitemap_pages():
    with _client() as client:
        for path in SITEMAP_PATHS:
            r = client.get(path)
            assert r.status_code == 200, path
            headings = _headings(r.text)
            assert headings, path
            assert headings[0][0] == "h1", (path, headings[:3])
            assert sum(1 for tag, _ in headings if tag == "h1") == 1, path
            empty = [(tag, text) for tag, text in headings if not text]
            assert not empty, (path, empty)


def test_feedback_title_is_not_a_heading():
    with _client() as client:
        r = client.get("/study")
    assert r.status_code == 200
    assert '<p id="feedbackTitle" class="font-semibold text-lg">Góp ý / Báo lỗi</p>' in r.text
    assert 'aria-labelledby="feedbackTitle"' in r.text


def test_modal_and_tour_headings_have_default_text():
    with _client() as client:
        grammar = client.get("/grammar").text
        foundations = client.get("/foundations").text
        study = client.get("/study").text
    assert ">Chi tiết điểm ngữ pháp</h2>" in grammar
    assert ">Chi tiết kiến thức nền</h2>" in foundations
    assert '<h3 id="studyTourTitle">Chọn khóa học</h3>' in study


def test_logo_links_have_accessible_name():
    with _client() as client:
        html = client.get("/").text
    # Logo sidebar + logo header mobile deu ve trang chu, co aria-label
    # (sidebar chua chu nhin thay theo WCAG 2.5.3, header mobile chi icon).
    assert '<a href="/" aria-label="Marubatsu まるばつ — về trang chủ"' in html
    assert '<a href="/" aria-label="Về trang chủ"' in html
