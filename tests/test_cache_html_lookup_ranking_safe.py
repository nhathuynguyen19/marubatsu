"""Cache HTML Lookup/Ranking an toan sau rollback #529/#547.

Khoa dung trinh tu loi Home/Study failed/cancelled: hover/prefetch va
click khong fetch content hai lan, khong timeout fallback khi fetch
con chay (mang cham hon 15s van khong cancelled), SW
content-only cache-first thuan khong fetch nen, Ranking co snapshot
khong GET lai (chi nut Tai lai). Cache HTML lau dai ap lai an toan
(khong khoi phuc nguyen #529) khoa o test_html_long_cache_safe.py.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_sw_content_only_cache_first_no_background_fetch():
    for rel in ("tools/gen-sw.py", "frontend/sw.js"):
        src = read(rel)
        block_start = src.index("HTML route sach + content-only: long cache")
        block = src[block_start:src.index("// API: tra cache truoc", block_start)]
        assert "isHtmlLongPath(url.pathname)" in block
        # A124: chuyen tab fetch content-only cung kiem manifest truoc
        # khi tra long cache (tab cu khong giu content truoc deploy).
        assert "url.pathname.indexOf('/content-only/') === 0" in block
        assert block.count("checkManifest().then(function ()") >= 2
        # Reload/dieu huong: kiem manifest dung mot lan truoc khi tra trang.
        assert "checkManifest().then(function ()" in block
        assert "serveHtmlLong(htmlPath, true)" in block
    # serveHtmlLong: long cache truoc, CACHE sau, ca hai thieu moi fetch,
    # khong fetch nen song song voi hit.
    gen = read("tools/gen-sw.py")
    fn = gen[gen.index("function serveHtmlLong"):gen.index(
        "var SHELL_CRITICAL")]
    assert fn.index("lc.match(path)") < fn.index("caches.match(path)")
    assert fn.index("caches.match(path)") < fn.index("fetch(path)")
    assert fn.count("fetch(path)") == 1
    assert "checkManifestInflight" in gen
    assert "oldFiles[f] !== manifest.files[f]" in gen


def test_tab_shell_shared_inflight_cache_first_no_timeout_fallback():
    src = read("frontend/assets/tab-shell.js")
    assert "var contentInflight = {};" in src
    assert "function fetchContentHtml(path)" in src
    assert "if (contentInflight[path]) return contentInflight[path];" in src
    # A124: khong doc Cache API truc tiep (bo qua SW checkManifest);
    # fetch qua SW/no-store, SW kiem manifest roi tra long cache.
    fn = src[src.index("function fetchContentHtml"):src.index("function prefetchView")]
    assert "caches.match(url)" not in fn
    assert "cache: 'no-store'" in fn
    # Truoc chuyen tab: gate kiem manifest, version doi thi tai lai.
    assert "window.MarubatsuManifestRecheck(false)" in src
    # Prefetch va go() dung chung mot duong, khong fetch truc tiep.
    assert "fetchContentHtml(path).then(function (html)" in src
    assert src.count("fetch('/content-only/'") == 0
    # Khong Promise.race/timeout fallback: fetch con chay thi cho tiep,
    # sau 15s chi doi nhan bao mang cham. Fallback location.assign chi
    # nam trong catch loi that.
    assert "Promise.race" not in src
    assert "reject(new Error('timeout'))" not in src
    assert "Mạng chậm, vẫn đang tải…" in src
    go = src[src.index("pendingView = path;"):src.index(
        "document.addEventListener('click'")]
    assert go.index("fetchContentHtml(path).then") < go.index(
        "window.location.assign(path)")
    assert "}).catch(function () {" in go
    # Chuyen tab nhanh: fetch cu xong thi giu prebuilt, bam lai khong
    # fetch lai cung content.
    assert "if (seq !== goSeq) {" in go
    assert "prebuilt[path] = tpl.content;" in go


def test_ranking_snapshot_no_get_only_reload():
    for rel in ("frontend/src/content/ranking/index.html",
                "frontend/content-only/ranking.html",
                "frontend/xep-hang.html"):
        src = read(rel)
        tail = src[src.index("var snap0 = readSnapshot();"):]
        snap_branch = tail[:tail.index("} else {")]
        assert "LAST_LOAD_AT = snap0.at || 0;" in snap_branch
        assert "armCooldown();" in snap_branch
        assert "loadAll();" not in snap_branch
        else_branch = tail[tail.index("} else {"):tail.index("})();")]
        assert "renderSkeleton();" in else_branch
        assert "loadAll();" in else_branch
