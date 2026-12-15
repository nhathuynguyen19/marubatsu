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

import re
from html import escape as html_escape
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response

from app.config import settings
from app.frontend import ROUTES

# route -> (tieu de, mo ta). Chi route nao co trong ROUTES
# moi vao sitemap (tu cap nhat khi route doi, vd /study -> /vocabulary).
# Sitemap chi chua <loc>: khong co nguon ngay sua that tung trang o
# runtime (mtime file generated doi moi lan deploy, noi dung con doi
# tu database) nen khong phat lastmod/changefreq/priority gay hieu
# lam la moi trang cung sua mot ngay / cap nhat hang tuan.
PUBLIC_PAGES: dict[str, tuple[str, str]] = {
    "/": (
        "Marubatsu — Học tiếng Nhật mỗi ngày",
        "Học từ vựng và ngữ pháp tiếng Nhật Marugoto A1 + A2 với lặp lại ngắt quãng FSRS, luyện viết kanji và tra cứu nhanh.",
    ),
    "/vocabulary": (
        "Marubatsu — Học từ vựng tiếng Nhật Marugoto",
        "Học từ vựng Marugoto A1 + A2 theo bài, viết thử từng chữ, nghe phát âm, ôn đúng hạn bằng FSRS.",
    ),
    "/study": (
        "Marubatsu — Học từ vựng tiếng Nhật Marugoto",
        "Học từ vựng Marugoto A1 + A2 theo bài, viết thử từng chữ, nghe phát âm, ôn đúng hạn bằng FSRS.",
    ),
    "/grammar": (
        "Marubatsu — Ngữ pháp tiếng Nhật Marugoto",
        "Điểm ngữ pháp Marugoto A1 + A2 gắn với bài học, ví dụ và ôn tập cùng tiến độ từ vựng.",
    ),
    "/foundations": (
        "Marubatsu — Kiến thức nền tiếng Nhật",
        "Kiến thức nền tiếng Nhật cho người mới: phát âm, chữ viết và nền tảng trước khi học Marugoto.",
    ),
    "/lookup": (
        "Marubatsu — Tra cứu từ vựng tiếng Nhật",
        "Tra cứu từ vựng tiếng Nhật Marugoto: nghĩa tiếng Việt, kanji, cách đọc và bài xuất hiện.",
    ),
    "/kana": (
        "Marubatsu — Bảng chữ cái Hiragana Katakana",
        "Bảng chữ cái hiragana và katakana đầy đủ kèm romaji, bấm để nghe phát âm từng chữ.",
    ),
    "/kanji": (
        "Marubatsu — Học Kanji",
        "Kanji trong Marugoto A1 + A2: nghĩa Hán-Việt, cách đọc, nét viết và luyện viết từng chữ.",
    ),
    "/ranking": (
        "Marubatsu — Xếp hạng học viên",
        "Bảng xếp hạng tiến độ học từ vựng Marugoto của học viên Marubatsu.",
    ),
    "/gioi-thieu": (
        "Marubatsu — Bí kíp học Marugoto | Học từ vựng A1–A2 theo bài",
        # Counts dong tu database (cache backend): {lessons}/{words}/...
        # chi dien khi co counts; khong co thi bo cau so lieu (khong ghi cung).
        "Tiếng Nhật khó, có Marubatsu — Bí kíp học Marugoto. Học từ vựng Marugoto A1–A2 theo bài: {lessons} bài, {words} từ, {grammar_points} điểm ngữ pháp, {kanji} kanji, {written_characters} chữ luyện viết theo thứ tự nét, ôn cách quãng để nhớ lâu. Học thử miễn phí, không cần tài khoản.",
    ),
    "/privacy-policy": (
        "Marubatsu — Chính sách bảo mật",
        "Chính sách bảo mật và xử lý dữ liệu cá nhân của Marubatsu.",
    ),
    "/terms-of-use": (
        "Marubatsu — Điều khoản sử dụng",
        "Điều khoản sử dụng Marubatsu: quyền học tập cá nhân, cấm crawl, "
        "tải hàng loạt và tái xuất bản dữ liệu.",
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
    "/manager",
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
    "/manager",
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


# FAQ hien thi tren /gioi-thieu (frontend/src/content/gioi-thieu):
# JSON-LD FAQPage phai khop nguyen van noi dung tren trang, khong bia
# cau hoi/tra loi moi. Counts trong cau giao trinh dien dong tu
# database nhu meta; thieu counts thi bo so lieu, khong ghi cung.
GIOI_THIEU_FAQ: tuple[tuple[str, str], ...] = (
    (
        "Người mới bắt đầu thì nên học từ đâu?",
        "Bạn cứ bắt đầu từ bài đầu tiên của khóa A1-1 và học theo thứ tự lộ trình Marugoto A1–A2. Mỗi bài đều có luyện viết tay từng chữ theo thứ tự nét để bạn làm quen ngay từ đầu. Chưa biết bảng chữ cái thì mở mục Bảng chữ cái học trước cũng được.",
    ),
    (
        "Tôi có cần tạo tài khoản để học không?",
        "Không cần — chưa đăng nhập bạn vẫn học được ngay, tiến độ lưu trên máy của bạn. Khi đăng ký tài khoản, tiến độ được đồng bộ để bạn học tiếp trên thiết bị khác.",
    ),
    (
        "Tôi có học trên điện thoại được không?",
        "Được. Marubatsu chạy ngay trên trình duyệt điện thoại, giao diện tự co theo màn hình nhỏ, viết tay bằng ngón tay trên ô ly vẫn thoải mái.",
    ),
    (
        "Mất mạng thì có học được không?",
        "Có. Dữ liệu bài học được lưu trên máy của bạn nên mất mạng vẫn học và ôn tiếp được, lịch ôn cách quãng vẫn chạy bình thường.",
    ),
    (
        "Marubatsu sử dụng giáo trình nào?",
        "Marubatsu học theo giáo trình Marugoto trình độ A1–A2 với {lessons} bài, gồm {words} từ vựng, {grammar_points} điểm ngữ pháp và {kanji} kanji xếp theo một lộ trình rõ ràng.",
    ),
    (
        "FSRS giúp ôn tập thế nào?",
        "Hệ thống xếp lịch ôn dựa trên mức thuộc của từng từ, ưu tiên từ đến hạn, từ chưa thuộc và từ đã quên — ôn đúng lúc sắp quên thay vì ôn dàn trải.",
    ),
    (
        "Tiến độ học của tôi được lưu ở đâu?",
        "Nếu chưa đăng nhập, tiến độ lưu trực tiếp trên máy của bạn. Nếu bạn đăng ký tài khoản, tiến độ được đồng bộ theo tài khoản để học tiếp ở thiết bị khác.",
    ),
)

_FAQ_COUNTS_FALLBACK = (
    "Marubatsu học theo giáo trình Marugoto trình độ A1–A2, gồm "
    "từ vựng, điểm ngữ pháp và kanji xếp theo một lộ trình rõ ràng."
)


def _fill_counts_template(template: str, counts: dict | None, fallback: str) -> str:
    if "{" not in template:
        return template
    if counts and all(isinstance(counts.get(k), int) for k in _COUNT_KEYS):
        return template.format(
            **{k: _fmt_count(counts[k]) for k in _COUNT_KEYS}
        )
    return fallback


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
        title, description = PUBLIC_PAGES[route]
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
        # Moi trang cong khai dung chung anh chia se 1200x630 (khong
        # icon 128px): snippet mang xa hoi hien anh lon, Twitter card
        # large. Alt theo tung trang; rieng /gioi-thieu alt chua
        # counts dong tu database nhu meta.
        og_image = base + "/assets/img/og-gioi-thieu-1200x630.png"
        if route == "/gioi-thieu":
            og_alt = _fill_counts(
                "Tiếng Nhật khó, có Marubatsu — Bí kíp học Marugoto. "
                "Học từ vựng Marugoto A1–A2 theo bài: {lessons} bài, "
                "{words} từ, {grammar_points} ngữ pháp, {kanji} kanji, "
                "{written_characters} chữ luyện viết theo thứ tự nét",
                counts,
            )
        else:
            og_alt = f"{title} — {description}"
        tags.append(f'<meta property="og:image" content="{html_escape(og_image, quote=True)}">')
        tags.append('<meta property="og:image:width" content="1200">')
        tags.append('<meta property="og:image:height" content="630">')
        tags.append(f'<meta property="og:image:alt" content="{html_escape(og_alt, quote=True)}">')
        tags.append('<meta name="twitter:card" content="summary_large_image">')
        tags.append(f'<meta name="twitter:title" content="{html_escape(title, quote=True)}">')
        tags.append(f'<meta name="twitter:description" content="{html_escape(description, quote=True)}">')
        tags.append(f'<meta name="twitter:image" content="{html_escape(og_image, quote=True)}">')
        tags.append(f'<meta name="twitter:image:alt" content="{html_escape(og_alt, quote=True)}">')
        import json as _json

        # JSON-LD @graph: WebSite co dinh trang chu (khong doi theo
        # tung trang), WebPage cho URL hien tai; /gioi-thieu them
        # FAQPage khop FAQ hien thi tren trang.
        website_id = base + "/#website"
        graph: list[dict] = [
            {
                "@type": "WebSite",
                "@id": website_id,
                "name": "Marubatsu",
                "url": base + "/",
                "description": PUBLIC_PAGES["/"][1],
                "inLanguage": "vi",
            },
            {
                "@type": "WebPage",
                "@id": canonical + "#webpage",
                "url": canonical,
                "name": title,
                "description": description,
                "isPartOf": {"@id": website_id},
                "primaryImageOfPage": og_image,
                "inLanguage": "vi",
            },
        ]
        if route == "/gioi-thieu":
            graph.append(
                {
                    "@type": "FAQPage",
                    "@id": canonical + "#faq",
                    "url": canonical,
                    "isPartOf": {"@id": website_id},
                    "inLanguage": "vi",
                    "mainEntity": [
                        {
                            "@type": "Question",
                            "name": question,
                            "acceptedAnswer": {
                                "@type": "Answer",
                                "text": _fill_counts_template(
                                    answer, counts, _FAQ_COUNTS_FALLBACK
                                ),
                            },
                        }
                        for question, answer in GIOI_THIEU_FAQ
                    ],
                }
            )
        tags.append(
            '<script type="application/ld+json">'
            + _json.dumps(
                {"@context": "https://schema.org", "@graph": graph},
                ensure_ascii=False,
            ).replace("</", "<\\/")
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
        loc = base + ("/" if route == "/" else route)
        out.append("  <url>")
        out.append(f"    <loc>{xml_escape(loc)}</loc>")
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
