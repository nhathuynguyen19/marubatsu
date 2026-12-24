"""A124 root-cause fix: tour z110 + forced reload on new SHA.

President 24/12 approved plan "tour z110 + ep tai ban moi": fresh live
bytes had no covering layer, but a tab opened before deploy kept stale
study DOM where #loadNotice z90 / chat bubble z85 covered the docked
step-2 buttons and taps scrolled instead of clicking. Fix locks:
- tour overlay z-index 110 above loadNotice (90), chat bubble (85),
  chat scrim (89), sync modal (100), sync toast (101); card explicit
  z-index inside the overlay stacking context;
- no overlay touchmove preventDefault (Android tap cancellation);
  touch-action:none still locks hand swipe; guide buttons get a
  touchend fallback with synthesized-click suppression;
- sw-register rechecks /__manifest on load, visibility return, focus,
  bfcache pageshow and before tab switch (tab-shell gate); SHA version
  change forces exactly one reload per version (session marker, no
  loop), deferred while sync is running;
- tab-shell never reads Cache API directly for content-only (that
  bypassed SW checkManifest); SW rechecks manifest before serving
  content-only from the long cache.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
STUDY_FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_tour_z110_above_notices_card_explicit_z():
    for f in STUDY_FILES:
        text = f.read_text(encoding="utf-8")
        assert ("#studyTourOverlay { position: fixed; inset: 0; "
                "z-index: 110; display: none; pointer-events: auto; "
                "touch-action: none;") in text, f
        assert "#studyTourCard { position: fixed; z-index: 1;" in text, f
        assert "#studyTourSpot { position: fixed; z-index: 0;" in text, f
        # Outside still blocked, swipe still locked, bubble hidden.
        assert "body.study-tour-open #mbChatBubble" in text, f
        assert "body.study-tour-open #loadNotice" in text, f


def test_touch_fallback_no_touchmove_prevent_default():
    for f in STUDY_FILES:
        text = f.read_text(encoding="utf-8")
        assert '$("studyTourOverlay").addEventListener("touchmove"' not in text, f
        assert "var bindTourButton = function (btn, action)" in text, f
        assert 'btn.addEventListener("touchend"' in text, f
        assert "Date.now() - lastTouchAt < 700" in text, f
        assert "bindTourButton(skip," in text, f
        assert "bindTourButton(back," in text, f
        assert "bindTourButton(next," in text, f
        # Wheel lock for desktop scroll stays.
        assert '$("studyTourOverlay").addEventListener("wheel"' in text, f


def test_manifest_recheck_forced_reload_once_per_version():
    src = read("frontend/assets/sw-register.js")
    assert "window.MarubatsuManifestRecheck = checkManifestVersion;" in src
    assert "fetch('/__manifest', { cache: 'no-store' })" in src
    assert "'marubatsu-manifest-reloaded-version'" in src
    assert "already === manifest.version" in src
    assert "stored.version === manifest.version" in src
    # Recheck triggers: load, visibility return, focus, bfcache.
    assert "document.addEventListener('visibilitychange'" in src
    assert "window.addEventListener('focus'" in src
    assert "window.addEventListener('pageshow'" in src
    assert "e.persisted" in src
    # Reload never cuts a running sync.
    assert "function reloadWhenSyncDone()" in src
    assert "Đã có bản mới — sẽ tải lại sau khi đồng bộ xong" in src


def test_tab_shell_gate_and_no_direct_cache_api():
    src = read("frontend/assets/tab-shell.js")
    fn = src[src.index("function fetchContentHtml"):
             src.index("function prefetchView")]
    assert "caches.match(url)" not in fn
    assert "cache: 'no-store'" in fn
    gate = src[src.index("function go(path, push)"):
               src.index("/* Mobile bam Chatbot")]
    assert "window.MarubatsuManifestRecheck(false)" in gate
    assert "if (changed) return;" in gate
    assert "goInternal(path, push);" in gate


def test_sw_content_only_manifest_recheck_before_long_cache():
    for rel in ("tools/gen-sw.py", "frontend/sw.js"):
        src = read(rel)
        block_start = src.index("HTML route sach + content-only")
        block = src[block_start:src.index("// API: tra cache truoc",
                                           block_start)]
        assert "url.pathname.indexOf('/content-only/') === 0" in block, rel
        assert block.count("checkManifest().then(function ()") >= 2, rel
        assert "serveHtmlLong(htmlPath, false)" in block, rel
        assert "serveHtmlLong(htmlPath, true)" in block, rel
