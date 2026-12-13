"""Regression cache-first content-only + Ranking snapshot (Chủ tịch chốt 13/12).

Exact-sequence yêu cầu:
- Load/reload Home: prefetch content-only ranking/lookup trả từ precache
  SW, 0 GET mạng nền (không stale-while-revalidate cho content-only/*.html).
- Vào Ranking đã có snapshot: hiện dữ liệu cũ, 0 GET /ranking/data.
- Bấm Tải lại: đúng 1 GET period=all (cooldown chống spam giữ nguyên).
- Chưa có snapshot: GET lần đầu như cũ.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN_SW = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
SW = (ROOT / "frontend/sw.js").read_text(encoding="utf-8")
RANKING = (ROOT / "frontend/src/content/ranking/index.html").read_text(
    encoding="utf-8")
SHELL = (ROOT / "frontend/assets/tab-shell.js").read_text(encoding="utf-8")


def test_content_only_cache_first_no_background_fetch():
    for src in (GEN_SW, SW):
        # Mọi content-only nằm trong cache HTML lâu dài, kiểm manifest
        # SHA trước khi trả; SHA chưa đổi thì 0 GET HTML, không SWR nền.
        assert "marubatsu-html-long-v1" in src
        assert "'/content-only/lookup.html'" in src
        assert "'/content-only/ranking.html'" in src
        assert "'/content-only/home.html'" in src
        html_block = src[src.index("HTML_LONG_PATHS.indexOf(url.pathname)"):]
        assert "checkManifest().then(serveHtml)" in html_block
        assert html_block.index("checkManifest().then(serveHtml)") < \
            html_block.index("// Tai san cung origin: tra cache truoc, cap nhat nen.")
        serve = src[src.index("function serveHtmlLong"):]
        serve = serve[:serve.index("self.addEventListener('fetch'")]
        assert "lc.match(key)" in serve
        assert "if (hit)" in serve
        # Chỉ fetch khi cache lâu dài + cache cũ đều thiếu.
        assert serve.index("lc.match(key)") < serve.index("fetch(req)")


def test_prefetch_no_fetch_when_cache_version_unchanged():
    # Exact-sequence prefetch ranking/lookup: kiểm Cache API trước;
    # có bản cache (version chưa đổi) thì dựng DOM từ cache, không gọi
    # fetch prefetch nữa; chỉ cache miss mới fetch đúng một đường.
    helper = SHELL.split("function fetchContentHtml", 1)[1].split(
        "function prefetchView", 1)[0]
    prefetch = SHELL.split("function prefetchView", 1)[1].split(
        "function schedulePrefetch", 1)[0]
    assert "['/ranking', '/lookup'].forEach(prefetchView)" in SHELL
    assert "fetchContentHtml(url)" in prefetch
    assert "caches.match(url)" in helper
    assert helper.index("caches.match(url)") < helper.index("fetch(url")
    assert "if (hit && hit.ok) return hit.text();" in helper
    assert helper.count("fetch(url") == 1
    # Chuyển tab mọi view (gồm Home) cũng đọc Cache API trước.
    go = SHELL.split("function go(path, push)", 1)[1]
    assert "fetchContentHtml(url)" in go
    assert "fetch(url" not in go
    # Dựng sẵn DOM không chạy script/GET dữ liệu của view đích.
    assert "executeScripts" not in prefetch
    assert "/ranking/data" not in prefetch


def test_ranking_snapshot_no_get_until_reload():
    tail = RANKING.rsplit("var snap0 = readSnapshot();", 1)[1]
    snap_branch, else_branch = tail.split("} else {", 1)
    # Có snapshot: hiện cũ + cooldown theo thời điểm snapshot, không GET.
    assert "CACHE = snap0.data;" in snap_branch
    assert "LAST_LOAD_AT = snap0.at || 0;" in snap_branch
    assert "applyPeriod(PERIOD);" in snap_branch
    assert "loadAll()" not in snap_branch
    assert "fetch(" not in snap_branch
    # Chưa có snapshot: skeleton + GET lần đầu đúng một đường period=all.
    assert "renderSkeleton();" in else_branch
    assert "loadAll();" in else_branch
    assert RANKING.count("/ranking/data?limit=100&period=all") == 1
    # Tải lại là đường GET duy nhất sau đó, cooldown chống spam giữ nguyên.
    assert "reloadEl.addEventListener('click', function () { loadAll(); })" \
        in RANKING
    assert "RELOAD_COOLDOWN_MS = 10000" in RANKING
