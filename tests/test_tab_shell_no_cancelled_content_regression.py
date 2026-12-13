"""Regression Home/Study failed/cancelled (14/12/2026).

Trinh tu loi: hover link Study kich prefetchView fetch study.html,
click ngay sau do go() fetch study.html lan hai song song; mang cham
body chua tai xong sau 5s thi timeout fallback location.assign lam
trinh duyet huy ca hai request (net::ERR_ABORTED / cancelled) du
server tra 200. Khoa: mot fetch dung chung, Cache API truoc fetch,
timeout fallback 15s.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHELL = (ROOT / "frontend/assets/tab-shell.js").read_text(encoding="utf-8")


def test_hover_prefetch_and_click_share_one_inflight_fetch():
    assert "var contentInflight = {};" in SHELL
    assert "if (contentInflight[path]) return contentInflight[path];" in SHELL
    # Ca prefetch lan go() di qua fetchContentHtml, khong fetch truc tiep
    # content-only o hai duong rieng nua.
    # 1 dinh nghia + 2 duong goi (prefetch, go)
    assert SHELL.count("fetchContentHtml(path)") == 3
    assert SHELL.count("fetch(url, { credentials: 'same-origin' })") == 1


def test_cache_api_checked_before_network_fetch():
    body = SHELL.split("function fetchContentHtml(path) {", 1)[1]
    assert body.index("caches.match(url)") < body.index("fetch(url,")


def test_fallback_timeout_not_5s_that_cancels_slow_body():
    assert "15000" in SHELL
    assert "reject(new Error('timeout')); }, 5000)" not in SHELL
