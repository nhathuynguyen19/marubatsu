"""Cache HTML lau dai ap lai an toan (khong khoi phuc nguyen #529).

Khoa cac cong trong packet-home-study-slow-no-cancelled.md muc danh gia
09:29 14/12/2026:
- long cache HTML/content-only giu qua bump CACHE release, kana long
  cache giu nguyen rieng;
- reload kiem /__manifest dung mot lan (dedupe inflight toi khi work
  xong that, khong race timeout 3s), chi GET file SHA doi/thieu;
- checkManifest khong nuot loi: chi danh dau dong bo file fetch+put
  thanh cong, file loi giu SHA cu de lan kiem sau retry dung file;
- bypass token/API/auth/sync/custom/feedback/admin/study/ranking data
  giu nguyen; dieu huong la/404 khong cache ban 404 vao long cache;
- gioi han counts fallback ghi ro trong gen-sw.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_html_long_cache_kept_across_release_bump():
    for rel in ("tools/gen-sw.py", "frontend/sw.js"):
        src = read(rel)
        assert "var HTML_LONG_CACHE = 'marubatsu-html-long-v1';" in src
        assert "var LONG_CACHE = 'marubatsu-kana-long-v1';" in src
        # Activate chi xoa cache release cu, giu ca hai long cache.
        assert ("k !== CACHE && k !== LONG_CACHE && "
                "k !== HTML_LONG_CACHE") in src
        # Route sach + content-only + 404 nam trong long cache paths.
        for path in ("'/'", "'/study'", "'/ranking'", "'/lookup'",
                     "'/gioi-thieu'", "'/404.html'"):
            assert path in src
        assert "HTML_CONTENT_PATHS" in src
        assert "'/content-only/' + n + '.html'" in src


def test_check_manifest_no_race_no_swallowed_errors_retry():
    gen = read("tools/gen-sw.py")
    fn = gen[gen.index("function checkManifest()"):gen.index(
        "self.addEventListener('fetch'")]
    # Khong race timeout lam mat dedupe; inflight chi xoa khi work xong.
    assert "Promise.race" not in fn
    assert "setTimeout" not in fn
    assert "checkManifestInflight = work.then" in fn
    # Manifest da luu doc/ghi o long cache (giu qua bump CACHE).
    assert "caches.open(HTML_LONG_CACHE)" in fn
    assert "lc.match('__manifest')" in fn
    assert "lc.put('__manifest'" in fn
    # Chi GET file SHA doi; HTML thieu long cache thi chep CACHE truoc,
    # ca hai thieu moi tai dung file thieu.
    assert "oldFiles[f] !== manifest.files[f]" in fn
    assert "toFetch.push(f);" in fn
    # Khong nuot loi: non-200 nem loi, chi fetch+put xong moi ghi SHA moi
    # vao nextFiles; loi giu SHA cu de retry lan kiem sau.
    assert "throw new Error('manifest fetch '" in fn
    assert "nextFiles[f] = manifest.files[f];" in fn
    assert fn.index("return Promise.all(puts);") < fn.rindex(
        "nextFiles[f] = manifest.files[f];")
    assert "catch(function () {});" not in fn.split("fetchWorker")[1]
    # Khong luu nguyen manifest moi vo dieu kien nhu #529.
    assert "JSON.stringify(manifest)" not in fn
    assert "files: nextFiles" in fn
    # File bi xoa khoi manifest thi xoa khoi CACHE + long cache.
    assert "lc.delete(path)" in fn
    assert "delete nextFiles[f];" in fn


def test_install_copy_unchanged_html_no_get():
    gen = read("tools/gen-sw.py")
    install = gen[gen.index("self.addEventListener('install'"):gen.index(
        "self.addEventListener('activate'")]
    # Chuyen HTML + manifest cu sang long cache truoc khi activate xoa
    # cache cu; HTML da co trong long cache thi precache bo qua (0 GET).
    assert "lc.match('__manifest')" in install
    assert "HTML_LONG_PATHS.filter" in install
    assert "if (hit) return null;" in install
    # Chi HTML tai tuoi that luc install moi ghi SHA moi vao manifest
    # gieo; HTML bo qua vi long cache hit giu SHA cu de checkManifest
    # tai dung file doi o reload sau (khong ket ban cu).
    assert "fetchedFreshHtml[path] = true;" in install
    assert "var shellFresh = path && fetchedFreshHtml[path];" in install
    # #367 gop tren nen #590: install chi precache SHELL_CRITICAL,
    # SHELL_DEFERRED warm nen sau activate; long cache/manifest seeding
    # cua #590 giu nguyen (assert o tren).
    assert "SHELL_CRITICAL.map" in install
    assert "SHELL_DEFERRED.map" not in install
    assert "function warmDeferred" in gen
    assert "marubatsu-warm-offline" in gen


def test_bypass_and_unknown_navigation_not_cached():
    gen = read("tools/gen-sw.py")
    fetch = gen[gen.index("self.addEventListener('fetch'"):]
    for bypass in ("url.pathname === '/__manifest'",
                   "url.pathname.indexOf('/auth/') === 0",
                   "url.pathname.indexOf('/custom-words') === 0",
                   "url.pathname.indexOf('/feedback') === 0",
                   "url.pathname.indexOf('/admin/') === 0",
                   "url.pathname.indexOf('/study/') === 0",
                   "url.pathname.indexOf('/ranking/data') === 0",
                   "url.searchParams.has('token')",
                   "url.pathname.indexOf('/sync/') === 0",
                   "url.pathname === '/catalog/delta'"):
        assert bypass in fetch, bypass
    # Bypass phai dung truoc nhanh HTML long cache.
    assert fetch.index("url.pathname.indexOf('/sync/') === 0") < fetch.index(
        "isHtmlLongPath(url.pathname)")
    # Dieu huong la/404: mang truoc, chi cache ban 200.
    nav = fetch[fetch.index("Dieu huong la"):fetch.index("// API:")]
    assert "if (res && res.status === 200)" in nav
    assert "HTML_LONG_CACHE" not in nav


def test_counts_fallback_limit_documented():
    gen = read("tools/gen-sw.py")
    assert "Gioi han counts" in gen
    assert "/sync/version" in gen
