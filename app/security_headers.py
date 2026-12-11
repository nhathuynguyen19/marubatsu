"""Header bao mat cho moi response HTTP (ra lo thong tin 11/12).

ASGI thuan nhu RequestTimingMiddleware: chi chen header vao
http.response.start, khong dem response. Chi cac header khong pha
hanh vi hien tai:
- X-Content-Type-Options: nosniff — trinh duyet khong doan MIME.
- X-Frame-Options: SAMEORIGIN + CSP frame-ancestors 'self' — chong
  nhung trang vao iframe site khac (clickjacking); tab-shell dung
  iframe cung origin nen khong anh huong. CSP chi frame-ancestors,
  khong han che script/style (trang co inline script/ALTCHA).
- Referrer-Policy: same-origin — URL chua token (reset/verify) khong
  lo qua Referer sang origin khac.
- Permissions-Policy: tat camera/microphone/geolocation (app khong dung).
- Cross-Origin-Opener-Policy: same-origin.
Khong dat HSTS o app: TLS do Cloudflare/Koyeb xu ly, tranh khoa cung
khi chay local HTTP.
Cache-Control asset tinh (Giam doc giao 11/12): asset co hash
immutable 1 nam, js/css/anh/font 1 ngay, html no-cache de deploy
moi thay ngay, API khong dat de tranh cache du lieu ca nhan.
"""

import re

_HASHED_ASSET = re.compile(r"[-.][0-9a-f]{8,}\.(js|css|png|jpg|jpeg|svg|webp|woff2?)$")
_STATIC_EXT = (".js", ".css", ".png", ".jpg", ".jpeg", ".svg", ".webp", ".ico", ".woff", ".woff2")


def cache_control_for(path: str) -> str | None:
    if _HASHED_ASSET.search(path):
        return "public, max-age=31536000, immutable"
    if path.endswith(_STATIC_EXT):
        return "public, max-age=86400"
    if path.endswith(".html") or path == "/":
        return "no-cache"
    return None


def cache_control_for(path: str) -> str | None:
    if path.startswith(
        ("/auth", "/sync", "/catalog", "/feedback", "/ranking", "/admin", "/study", "/kho")
    ):
        return "no-store"
    return None


class SecurityHeadersMiddleware:
    SECURITY_HEADERS = [
        (b"x-content-type-options", b"nosniff"),
        (b"x-frame-options", b"SAMEORIGIN"),
        (b"content-security-policy", b"frame-ancestors 'self'"),
        (b"referrer-policy", b"same-origin"),
        (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
        (b"cross-origin-opener-policy", b"same-origin"),
    ]

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message):
            if message.get("type") == "http.response.start":
                headers = message.setdefault("headers", [])
                existing = {name.lower() for name, _value in headers}
                for name, value in self.SECURITY_HEADERS:
                    if name not in existing:
                        headers.append((name, value))
                cache_control = cache_control_for(scope.get("path", ""))
                if cache_control and b"cache-control" not in existing:
                    headers.append(
                        (b"cache-control", cache_control.encode())
                    )
            await send(message)

        await self.app(scope, receive, send_with_security_headers)
