"""Regression keo xuong tai lai PWA (Chu tich duyet mock 13:43 15/12/2026).

Exact-sequence: o dinh trang keo xuong dan hoi -> chua du 72px tha ra
bat ve khong reload -> du nguong hien "Tha de tai lai" -> tha ra hien
"Dang tai lai..." roi reload. Modal/chatbot mo, giua trang, vuot ngang,
o nhap/canvas viet/vung cuon rieng khong kich hoat. Sync dang chay thi
hoan reload toi khi sync xong, khong cat ngang.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / "frontend/assets/pull-refresh.js"
LAYOUT = (ROOT / "frontend/src/layout.html").read_text(encoding="utf-8")
LANDING = (ROOT / "frontend/src/layout-landing.html").read_text(encoding="utf-8")
GEN_SW = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def _js():
    assert ASSET.exists(), "thieu frontend/assets/pull-refresh.js"
    return ASSET.read_text(encoding="utf-8")


def test_wired_once_in_app_and_landing_layouts_and_precache():
    js = _js()
    for layout in (LAYOUT, LANDING):
        assert layout.count('<script src="assets/pull-refresh.js" defer></script>') == 1
        assert 'id="appColumn"' in layout
    assert "'assets/pull-refresh.js'" in GEN_SW
    assert "tests/test_pull_to_refresh_pwa_regression.py" in CI
    assert "window.MarubatsuPullRefresh" in js


def test_threshold_elastic_states_and_reload_only_after_release():
    js = _js()
    assert "var THRESHOLD = 72;" in js
    assert "var MAX_PULL = 120;" in js
    assert "Math.sqrt(dy) * 9" in js  # dan hoi nhu mock
    for text in ("Kéo xuống để tải lại", "Thả để tải lại", "Đang tải lại…"):
        assert text in js, text
    # Chi reload o nhanh tha tay du nguong, khong reload khi dang keo.
    assert "if (!cancelled && claimed && pullPx >= THRESHOLD)" in js
    assert "resetPull(!cancelled && pullPx > 6);" in js
    assert "window.location.reload();" in js


def test_only_at_top_touch_and_not_blocking_scroll_card_or_chat():
    js = _js()
    assert "window.scrollY > 0" in js
    assert "e.pointerType !== 'touch' && e.pointerType !== 'pen'" in js
    # Khong preventDefault ngay khi cham: chi khoa khi da xac dinh keo doc
    # du xa o dinh trang, de cuon/vuot the binh thuong khong bi chan.
    assert "Math.abs(dx) > Math.abs(dy)" in js
    assert "dy < 8" in js
    assert "e.preventDefault();" in js
    for guard in ('input, textarea, select, [contenteditable="true"]',
                  "canvas, .write-cell, #writeGrid",
                  "#mbChatPanel, #mbChatBubble, #bottomNav",
                  "[data-pull-refresh-ignore]"):
        assert guard in js, guard


def test_modal_chatbot_and_inner_scrollers_block_gesture():
    js = _js()
    assert "body.classList.contains('mb-chat-modal-open')" in js
    assert "[aria-modal=\"true\"]" in js
    assert "isVisible(el)" in js
    assert "scrollableAncestor(target)" in js
    assert "el.scrollTop > 0" in js
    assert "overscroll" in js


def test_sync_running_defers_reload_with_status():
    js = _js()
    assert "window.MarubatsuSyncModal.isSyncing()" in js
    assert "Sẽ tải lại sau khi đồng bộ xong" in js
    assert "setInterval" in js
    # Marker resume cua sync-modal la lop du phong; pull-refresh khong
    # duoc reload thang khi sync dang chay.
    assert "if (isSyncing())" in js


def test_a11y_dark_minimal_reduced_motion_no_lookbehind():
    js = _js()
    assert "setAttribute('role', 'status')" in js
    assert "setAttribute('aria-live', 'polite')" in js
    assert "html.dark #pullRefreshIndicator" in js
    assert "body.study-minimal #pullRefreshIndicator" in js
    assert "prefers-reduced-motion: reduce" in js
    assert "safe-area-inset-top" in js
    assert "(?<=" not in js and "(?<!" not in js  # Safari iOS 15.8


def test_generated_pages_carry_asset():
    for path in ("frontend/index.html", "frontend/tra-cuu.html",
                 "frontend/gioi-thieu.html"):
        gen = (ROOT / path).read_text(encoding="utf-8")
        assert "pull-refresh" in gen, path
        assert 'id="appColumn"' in gen, path
