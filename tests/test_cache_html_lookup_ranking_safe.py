"""Cache HTML Lookup/Ranking an toan sau rollback #529/#547.

Khoa dung trinh tu loi Home/Study failed/cancelled: hover/prefetch va
click khong fetch content hai lan, khong timeout fallback khi fetch
con chay (mang cham hon 15s van khong cancelled), SW
content-only cache-first thuan khong fetch nen, Ranking co snapshot
khong GET lai (chi nut Tai lai). Khong dung cache HTML lau dai #529.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_sw_content_only_cache_first_no_background_fetch():
    for rel in ("tools/gen-sw.py", "frontend/sw.js"):
        src = read(rel)
        block_start = src.index("content-only/*.html: cache-first THUAN (Chu tich chot 13/12).")
        block = src[block_start:src.index("// API: tra cache truoc", block_start)]
        assert "url.pathname.indexOf('/content-only/') === 0" in block
        assert "caches.match(req).then(function (hit)" in block
        assert "if (hit) return hit;" in block
        # Cache miss moi fetch; khong co fetch nen song song voi hit
        # (SWR) trong khoi nay.
        assert block.count("fetch(req)") == 1
        assert "html-long" not in src
        assert "marubatsu-html-long" not in src
    # Reload dieu huong kiem version nhe mot lan: checkManifest dedupe
    # promise dang chay, chi tai file SHA doi.
    gen = read("tools/gen-sw.py")
    assert "checkManifestInflight" in gen
    assert "oldFiles[f] !== manifest.files[f]" in gen


def test_tab_shell_shared_inflight_cache_first_no_timeout_fallback():
    src = read("frontend/assets/tab-shell.js")
    assert "var contentInflight = {};" in src
    assert "function fetchContentHtml(path)" in src
    assert "if (contentInflight[path]) return contentInflight[path];" in src
    # Cache API truoc, hit thi khong fetch.
    fn = src[src.index("function fetchContentHtml"):src.index("function prefetchView")]
    assert fn.index("caches.match(url)") < fn.index("fetch(url")
    assert "if (hit && hit.ok) return hit.text();" in fn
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
