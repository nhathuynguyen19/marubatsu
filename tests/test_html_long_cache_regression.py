"""Regression cache HTML lâu dài mọi endpoint (mở rộng PR #529).

Exact-sequence yêu cầu:
- Mọi route HTML sạch (gồm Home) + 404 + mọi content-only nằm trong
  marubatsu-html-long-v1, không bị xóa khi bump CACHE release và không
  còn precache HTML vào cache release mỗi lần cài SW.
- Navigation/fetch HTML kiểm manifest SHA trước; SHA chưa đổi thì
  trả cache lâu dài, 0 GET HTML; SHA đổi chỉ GET đúng file đổi theo
  route sạch/content-only, không GET redirect .html.
- Tab-shell chuyển mọi view (gồm Home) đọc Cache API trước, chỉ
  cache miss mới fetch.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN_SW = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
SW = (ROOT / "frontend/sw.js").read_text(encoding="utf-8")
SHELL = (ROOT / "frontend/assets/tab-shell.js").read_text(encoding="utf-8")
FRONTEND_PY = (ROOT / "app/frontend.py").read_text(encoding="utf-8")


def _routes_from_frontend_py():
    block = FRONTEND_PY.split("ROUTES = {", 1)[1].split("\n}", 1)[0]
    return dict(re.findall(r'"([^"]+)":\s*"([^"]+\.html)"', block))


def test_all_html_routes_and_content_only_in_long_cache():
    routes = _routes_from_frontend_py()
    assert routes["/"] == "home.html"
    for src in (GEN_SW, SW):
        assert "var HTML_LONG_CACHE = 'marubatsu-html-long-v1';" in src
        for route, filename in routes.items():
            assert f"'{route}': '{filename}'" in src, route
        assert "'/404.html': '404.html'" in src
        for slug in ("home", "study", "grammar", "foundations", "kanji",
                     "ranking", "lookup", "add-words", "kana", "chatbot",
                     "admin"):
            assert f"'/content-only/{slug}.html'" in src, slug
        # Activate giữ cả hai cache lâu dài, chỉ xóa cache release cũ.
        assert "k !== CACHE && k !== LONG_CACHE && k !== HTML_LONG_CACHE" in src
    # SHELL precache chỉ tài sản tĩnh: không route/content-only HTML để
    # bump CACHE không tải lại HTML chưa đổi.
    shell_block = GEN_SW.split("shell = [", 1)[1].split("] + fonts + data", 1)[0]
    assert "content-only/" not in shell_block
    assert "'/'," not in shell_block and "'/study'" not in shell_block


def test_only_changed_sha_gets_html():
    for src in (GEN_SW, SW):
        check = src[src.index("function checkManifest()"):]
        check = check[:check.index("function populateFirstInstall()")]
        # So SHA với manifest đã lưu ở cache lâu dài (fallback cache cũ).
        assert "readStoredManifest()" in check
        assert "oldFiles[f] !== manifest.files[f]" in check
        # Chỉ changed mới fetch; HTML fetch theo route sạch/content-only.
        assert "changed.map" in check
        assert "fetch(key || ('/' + f), { cache: 'reload' })" in check
        assert "storeManifestFile(f, r)" in check
        # Cache thiếu thì chép cache cũ trước, chỉ thiếu thật mới GET.
        ensure = src[src.index("function ensureHtmlLongCopies"):]
        ensure = ensure[:ensure.index("function precacheShell()")]
        assert ensure.index("lc.match(key)") < ensure.index("caches.match(key)")
        assert ensure.index("caches.match(key)") < ensure.index("fetch(key")
        # Navigation HTML: manifest trước, rồi cache lâu dài; không còn
        # network-first fetch(req) cho route HTML.
        html_block = src[src.index("HTML_LONG_PATHS.indexOf(url.pathname)"):]
        assert "checkManifest().then(serveHtml).catch(serveHtml)" in html_block
        assert "serveHtmlLong(htmlKey, req)" in html_block
        assert "checkManifest().then(serve404).catch(serve404)" in html_block
        # Cài SW mới có manifest cũ thì đồng bộ changed + chép SHELL cũ,
        # không addAll precache lại toàn bộ.
        assert "checkManifest().then(precacheShell)" in src
        assert "c.addAll(SHELL)" not in src
        assert "caches.match(url)" in src[src.index("function precacheShell()"):]


def test_tab_shell_all_views_cache_api_first():
    helper = SHELL.split("function fetchContentHtml", 1)[1].split(
        "function prefetchView", 1)[0]
    assert helper.index("caches.match(url)") < helper.index("fetch(url")
    assert helper.count("fetch(url") == 1
    go = SHELL.split("function go(path, push)", 1)[1]
    assert "fetchContentHtml(url)" in go
    assert "fetch(url" not in go
    # Hover/touch dựng sẵn mọi view, không chỉ Ranking/Lookup; Home có
    # trong VIEWS/SLUGS nên quay về Home cũng đọc cache lâu dài.
    assert "'/': 'home'" in SHELL
    assert "if (path) prefetchView(path);" in SHELL
    assert "path === '/ranking' || path === '/lookup'" not in SHELL
