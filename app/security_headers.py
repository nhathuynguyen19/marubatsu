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
"""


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
            await send(message)

        await self.app(scope, receive, send_with_security_headers)
