"""SEO cho crawler: robots.txt, sitemap.xml, meta/canonical/OG,
xac minh Google/Bing, khoa IndexNow.

- Trang cong khai (PUBLIC_PAGES) vao sitemap + meta index,follow.
- Trang rieng tu/dang nhap (NOINDEX_ROUTES) meta noindex,nofollow va
  Disallow trong robots.txt.
- Canonical/OG dung APP_BASE_URL (production phai dat dung domain);
  chua dat (localhost) thi dung origin cua request de khong phat
  canonical localhost ra production.
- Xac minh: dat GOOGLE_SITE_VERIFICATION / BING_SITE_VERIFICATION
  thi chen meta tuong ung vao <head> moi trang.
- IndexNow: dat INDEXNOW_KEY thi phuc vu /<key>.txt chua khoa;
  gui URL bang tools/indexnow-ping.py.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from html import escape as html_escape
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response

from app.config import settings
from app.frontend import ROUTES, get_frontend_root

# route -> (tieu de, mo ta, priority). Chi route nao co trong ROUTES
# moi vao sitemap (tu cap nhat khi route doi, vd /study -> /vocabulary).
PUBLIC_PAGES: dict[str, tuple[str, str, float]] = {
    "/": (
        "Marubatsu — Học tiếng Nhật mỗi ngày",
        "Học từ vựng và ngữ pháp tiếng Nhật Marugoto A1 + A2 với lặp lại ngắt quãng FSRS, luyện viết kanji và tra cứu nhanh.",
        1.0,
    ),
    "/vocabulary": (
        "Học từ vựng tiếng Nhật Marugoto — Marubatsu",
        "Học từ vựng Marugoto A1 + A2 theo bài, viết thử từng chữ, nghe phát âm, ôn đúng hạn bằng FSRS.",
        0.9,
    ),
    "/study": (
        "Học từ vựng tiếng Nhật Marugoto — Marubatsu",
        "Học từ vựng Marugoto A1 + A2 theo bài, viết thử từng chữ, nghe phát âm, ôn đúng hạn bằng FSRS.",
        0.9,
    ),
    "/grammar": (
        "Ngữ pháp tiếng Nhật Marugoto — Marubatsu",
        "Điểm ngữ pháp Marugoto A1 + A2 gắn với bài học, ví dụ và ôn tập cùng tiến độ từ vựng.",
        0.8,
    ),
    "/foundations": (
        "Kiến thức nền tiếng Nhật — Marubatsu",
        "Kiến thức nền tiếng Nhật cho người mới: phát âm, chữ viết và nền tảng trước khi học Marugoto.",
        0.8,
    ),
    "/lookup": (
        "Tra cứu từ vựng tiếng Nhật — Marubatsu",
        "Tra cứu từ vựng tiếng Nhật Marugoto: nghĩa tiếng Việt, kanji, cách đọc và bài xuất hiện.",
        0.8,
    ),
    "/kana": (
        "Bảng chữ cái Hiragana Katakana — Marubatsu",
        "Bảng chữ cái hiragana và katakana đầy đủ kèm romaji, bấm để nghe phát âm từng chữ.",
        0.8,
    ),
    "/kanji": (
        "Học Kanji — Marubatsu",
        "Kanji trong Marugoto A1 + A2: nghĩa Hán-Việt, cách đọc, nét viết và luyện viết từng chữ.",
        0.8,
    ),
    "/ranking": (
        "Xếp hạng học viên — Marubatsu",
        "Bảng xếp hạng tiến độ học từ vựng Marugoto của học viên Marubatsu.",
        0.5,
    ),
    "/gioi-thieu": (
        "Tiếng Nhật khó, có Marubatsu — Bí kíp học Marugoto | Học từ vựng A1–A2 theo bài",
        # Counts dong tu database (cache backend): {lessons}/{words}/...
        # chi dien khi co counts; khong co thi bo cau so lieu (khong ghi cung).
        "Tiếng Nhật khó, có Marubatsu — Bí kíp học Marugoto. Học từ vựng Marugoto A1–A2 theo bài: {lessons} bài, {words} từ, {grammar_points} điểm ngữ pháp, {kanji} kanji, {written_characters} chữ luyện viết theo thứ tự nét, ôn cách quãng để nhớ lâu. Học thử miễn phí, không cần tài khoản.",
        0.9,
    ),
    "/privacy-policy": (
        "Chính sách bảo mật — Marubatsu",
        "Chính sách bảo mật và xử lý dữ liệu cá nhân của Marubatsu.",
        0.3,
    ),
    "/terms-of-use": (
        "Điều khoản sử dụng — Marubatsu",
        "Điều khoản sử dụng Marubatsu: quyền học tập cá nhân, cấm crawl, "
        "tải hàng loạt và tái xuất bản dữ liệu.",
        0.3,
    ),
}

NOINDEX_ROUTES = {
    "/login",
    "/register",
    "/forgot-password",
    "/reset-password",
    "/verify-email",
    "/profile",
    "/admin",
    "/add-words",
}

# Allow rieng trong robots.txt. /study la trang hoc cong khai (vao
# sitemap, index,follow) con /study/ la API con duoi router study
# (states...) phai cam crawler. "$" khop dung trang /study, khong
# mo cac duong con /study/...; ghi ro de crawler khop long khong
# chan nham trang va nguoi doc khong hieu la tu mau thuan.
ALLOW_PATHS = [
    "/study$",
]

# Duong dan API/khu rieng tu cam crawler trong robots.txt.
DISALLOW_PATHS = [
    "/api/",
    "/auth/",
    "/catalog/",
    "/kho/",
    "/custom-words/",
    "/study/",
    "/sync/",
    "/feedback/",
    "/admin",
    "/profile",
    "/login",
    "/register",
    "/forgot-password",
    "/reset-password",
    "/verify-email",
    "/add-words",
    "/__version",
    "/__manifest",
]

_INDEXNOW_KEY_RE = re.compile(r"^[A-Za-z0-9-]{8,128}$")


def base_url(request: Request | None = None) -> str:
    configured = (settings.app_base_url or "").rstrip("/")
    if configured and "localhost" not in configured and "127.0.0.1" not in configured:
        return configured
    if request is not None:
        return str(request.base_url).rstrip("/")
    return configured or "http://localhost:8000"


def public_routes() -> list[str]:
    return [route for route in PUBLIC_PAGES if route in ROUTES]


_COUNT_KEYS = (
    "courses", "lessons", "words", "occurrences", "grammar_points",
    "kanji", "foundations", "written_characters",
)


def _fmt_count(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _fill_counts(template: str, counts: dict | None) -> str:
    """Dien counts dong vao mo ta SEO. Thieu counts (cache backend chua
    san) thi bo phan so lieu thay vi ghi cung so cu co the sai."""
    if "{" not in template:
        return template
    if counts and all(isinstance(counts.get(k), int) for k in _COUNT_KEYS):
        return template.format(
            **{k: _fmt_count(counts[k]) for k in _COUNT_KEYS}
        )
    return (
        "Tiếng Nhật khó, có Marubatsu — Bí kíp học Marugoto. "
        "Học từ vựng Marugoto A1–A2 theo bài, viết tay từng chữ theo "
        "thứ tự nét, ôn cách quãng để nhớ lâu. "
        "Học thử miễn phí, không cần tài khoản."
    )


def seo_head_tags(
    route: str | None,
    request: Request | None = None,
    counts: dict | None = None,
) -> bytes:
    """Meta description/canonical/OG/Twitter/JSON-LD + verify.

    `counts` lay tu cache backend (CatalogCache.versions, nguon
    database, tai kiem tra 60s/dirty) de crawler thay so dung ma
    khong ghi cung trong source."""
    base = base_url(request)
    tags: list[str] = []
    if route in PUBLIC_PAGES:
        title, description, _priority = PUBLIC_PAGES[route]
        description = _fill_counts(description, counts)
        canonical = base + ("/" if route == "/" else route)
        tags.append(f'<meta name="description" content="{html_escape(description, quote=True)}">')
        tags.append('<meta name="robots" content="index,follow">')
        tags.append(f'<link rel="canonical" href="{html_escape(canonical, quote=True)}">')
        tags.append('<meta property="og:type" content="website">')
        tags.append('<meta property="og:site_name" content="Marubatsu">')
        tags.append(f'<meta property="og:title" content="{html_escape(title, quote=True)}">')
        tags.append(f'<meta property="og:description" content="{html_escape(description, quote=True)}">')
        tags.append(f'<meta property="og:url" content="{html_escape(canonical, quote=True)}">')
        if route == "/gioi-thieu":
            tags.append(f'<meta property="og:image" content="{html_escape(base + "/assets/img/og-gioi-thieu-1200x630.png", quote=True)}">')
            tags.append('<meta property="og:image:width" content="1200">')
            tags.append('<meta property="og:image:height" content="630">')
            og_alt = _fill_counts(
                "Tiếng Nhật khó, có Marubatsu — Bí kíp học Marugoto. "
                "Học từ vựng Marugoto A1–A2 theo bài: {lessons} bài, "
                "{words} từ, {grammar_points} ngữ pháp, {kanji} kanji, "
                "{written_characters} chữ luyện viết theo thứ tự nét",
                counts,
            )
            tags.append(f'<meta property="og:image:alt" content="{html_escape(og_alt, quote=True)}">')
            tags.append('<meta name="twitter:card" content="summary_large_image">')
            tags.append(f'<meta name="twitter:title" content="{html_escape(title, quote=True)}">')
            tags.append(f'<meta name="twitter:description" content="{html_escape(description, quote=True)}">')
            tags.append(f'<meta name="twitter:image" content="{html_escape(base + "/assets/img/og-gioi-thieu-1200x630.png", quote=True)}">')
            tags.append(f'<meta name="twitter:image:alt" content="{html_escape(og_alt, quote=True)}">')
        else:
            tags.append(f'<meta property="og:image" content="{html_escape(base + "/assets/img/icon-marubatsu-128.png", quote=True)}">')
            tags.append('<meta name="twitter:card" content="summary">')
        import json as _json

        tags.append(
            '<script type="application/ld+json">'
            + _json.dumps(
                {
                    "@context": "https://schema.org",
                    "@type": "WebSite",
                    "name": "Marubatsu",
                    "url": canonical,
                    "description": description,
                    "inLanguage": "vi",
                },
                ensure_ascii=False,
            )
            + "</script>"
        )
    elif route in NOINDEX_ROUTES or route is None:
        tags.append('<meta name="robots" content="noindex,nofollow">')
    google = getattr(settings, "google_site_verification", "") or ""
    if google:
        tags.append(f'<meta name="google-site-verification" content="{html_escape(google, quote=True)}">')
    bing = getattr(settings, "bing_site_verification", "") or ""
    if bing:
        tags.append(f'<meta name="msvalidate.01" content="{html_escape(bing, quote=True)}">')
    return ("\n".join(tags) + "\n").encode("utf-8")


def _lastmod(route: str) -> str | None:
    root = get_frontend_root()
    if root is None:
        return None
    rel = ROUTES.get(route)
    if not rel:
        return None
    try:
        mtime = os.path.getmtime(root / rel)
    except OSError:
        return None
    return datetime.fromtimestamp(mtime, tz=timezone.utc).date().isoformat()


def build_robots(request: Request) -> str:
    lines = ["User-agent: *", "Allow: /"]
    lines += [f"Allow: {path}" for path in ALLOW_PATHS]
    lines += [f"Disallow: {path}" for path in DISALLOW_PATHS]
    lines.append("")
    lines.append(f"Sitemap: {base_url(request)}/sitemap.xml")
    return "\n".join(lines) + "\n"


def build_sitemap(request: Request) -> str:
    base = base_url(request)
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for route in public_routes():
        _title, _desc, priority = PUBLIC_PAGES[route]
        loc = base + ("/" if route == "/" else route)
        out.append("  <url>")
        out.append(f"    <loc>{xml_escape(loc)}</loc>")
        lastmod = _lastmod(route)
        if lastmod:
            out.append(f"    <lastmod>{lastmod}</lastmod>")
        out.append("    <changefreq>weekly</changefreq>")
        out.append(f"    <priority>{priority:.1f}</priority>")
        out.append("  </url>")
    out.append("</urlset>")
    return "\n".join(out) + "\n"


def create_seo_router() -> APIRouter:
    router = APIRouter(include_in_schema=False)

    @router.get("/robots.txt")
    async def robots_txt(request: Request):
        return PlainTextResponse(
            build_robots(request),
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @router.get("/sitemap.xml")
    async def sitemap_xml(request: Request):
        return Response(
            build_sitemap(request),
            media_type="application/xml; charset=utf-8",
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @router.get("/{key}.txt")
    async def indexnow_key_file(key: str):
        configured = getattr(settings, "indexnow_key", "") or ""
        if configured and _INDEXNOW_KEY_RE.match(configured) and key == configured:
            return PlainTextResponse(
                configured,
                headers={"Cache-Control": "public, max-age=86400"},
            )
        raise HTTPException(status_code=404, detail="Not Found")

    return router
