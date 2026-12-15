"""Regression PWA standalone (Chủ tịch duyệt 15/12/2026).

Android Chrome cài app + iOS Safari Thêm vào Màn hình chính phải mở
Marubatsu độc lập (không thanh địa chỉ). Khóa: web app manifest
display standalone + start_url/scope gốc, icon 192/512/maskable đúng
kích thước thật, meta apple/mobile standalone ở mọi layout, backend
phục vụ /manifest.webmanifest đúng MIME + no-cache, SW bypass manifest
(luôn bản tươi) và precache icon ở deferred (không chặn install).
"""
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"

LAYOUTS = ("src/layout.html", "src/layout-landing.html",
           "src/layout-standalone.html")
META = (
    '<link rel="manifest" href="manifest.webmanifest">',
    '<meta name="mobile-web-app-capable" content="yes">',
    '<meta name="apple-mobile-web-app-capable" content="yes">',
    '<meta name="apple-mobile-web-app-status-bar-style" content="default">',
    '<meta name="apple-mobile-web-app-title" content="Marubatsu">',
    '<meta name="theme-color" media="(prefers-color-scheme: light)" '
    'content="#F8F9FA">',
    '<meta name="theme-color" media="(prefers-color-scheme: dark)" '
    'content="#0F0F0F">',
    '<link rel="apple-touch-icon" sizes="180x180" '
    'href="assets/img/apple-touch-icon.png">',
)


def _manifest():
    return json.loads(
        (FRONTEND / "manifest.webmanifest").read_text(encoding="utf-8"))


def _png_size(rel):
    data = (FRONTEND / rel).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", rel
    return struct.unpack(">II", data[16:24])


def test_manifest_standalone_scope_and_identity():
    m = _manifest()
    assert m["name"].startswith("Marubatsu")
    assert m["short_name"] == "Marubatsu"
    assert m["id"] == "/"
    assert m["start_url"] == "/"
    assert m["scope"] == "/"
    assert m["display"] == "standalone"
    assert m["background_color"] == "#F8F9FA"
    assert m["theme_color"] == "#F8F9FA"
    assert m["lang"] == "vi"


def test_manifest_icons_exist_with_real_sizes_and_maskable():
    icons = {(i["sizes"], i.get("purpose", "any")): i
             for i in _manifest()["icons"]}
    assert ("192x192", "any") in icons
    assert ("512x512", "any") in icons
    assert ("512x512", "maskable") in icons
    for icon in _manifest()["icons"]:
        assert icon["type"] == "image/png"
        src = icon["src"].lstrip("/")
        declared = tuple(int(n) for n in icon["sizes"].split("x"))
        assert _png_size(src) == declared, icon


def test_every_layout_links_manifest_and_standalone_meta():
    for rel in LAYOUTS:
        text = (FRONTEND / rel).read_text(encoding="utf-8")
        for tag in META:
            assert tag in text, (rel, tag)
    # Trang build thật (không chỉ layout nguồn) cũng phải có đủ.
    for page in ("home.html", "index.html", "gioi-thieu.html",
                 "dang-nhap.html", "404.html"):
        text = (FRONTEND / page).read_text(encoding="utf-8")
        for tag in META:
            assert tag in text, (page, tag)


def test_backend_serves_manifest_fresh_with_manifest_mime():
    from app.frontend import _is_allowed_rel, cache_control

    assert _is_allowed_rel("manifest.webmanifest")
    assert cache_control("manifest.webmanifest") == "no-cache"
    assert cache_control("/manifest.webmanifest") == "no-cache"


def test_sw_bypasses_manifest_and_precaches_icons_deferred():
    gen_sw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    sw = (FRONTEND / "sw.js").read_text(encoding="utf-8")
    for text in (gen_sw, sw):
        assert "url.pathname === '/manifest.webmanifest'" in text
        for rel in ("assets/img/icon-marubatsu-192.png",
                    "assets/img/icon-marubatsu-512.png",
                    "assets/img/icon-marubatsu-maskable-512.png"):
            assert rel in text, rel
    # Icon lớn ở deferred, không làm chậm install critical (cấu trúc dev);
    # main hiện một SHELL duy nhất thì icon nằm trong SHELL, manifest không precache.
    if "var SHELL_CRITICAL = [" in sw:
        critical = sw.split("var SHELL_CRITICAL = [", 1)[1].split("];", 1)[0]
        assert "icon-marubatsu-512" not in critical
        assert "manifest.webmanifest" not in critical
    else:
        shell = sw.split("var SHELL = [", 1)[1].split("];", 1)[0]
        assert "icon-marubatsu-512" in shell
        assert "manifest.webmanifest" not in shell
