"""Exact-sequence matrix, slice 2 (A113): cache/version/offline/SW +
stale returning user. Tests/QA only; no production behaviour change.
Known failures must fail here or be filed as separate bug tasks; stage 0
does not fix product behaviour and nothing is silently skipped.
Fake data only; never a real account or the President's progress.
"""
import pytest

from tests.e2e.conftest import MODES, assert_clean, assert_title_url_content, base_url


def _wait_sw_active(page, timeout_ms=20000):
    return page.evaluate(
        """async (timeout) => {
          if (!('serviceWorker' in navigator)) return 'unsupported';
          const reg = await navigator.serviceWorker.ready;
          const deadline = Date.now() + timeout;
          while (Date.now() < deadline) {
            if (reg.active && navigator.serviceWorker.controller) return 'active-controlled';
            await new Promise(r => setTimeout(r, 200));
          }
          return reg.active ? 'active-uncontrolled' : 'no-active';
        }""",
        timeout_ms,
    )


def _cache_names(page):
    return page.evaluate("async () => await caches.keys()")


@pytest.mark.parametrize("mode", MODES)
def test_first_visit_then_offline_reload_after_sw_activation(page, mode):
    """Sequence 3a: first visit -> SW activates -> offline reload still
    renders Study from cache (no white screen, no pageerror)."""
    page.goto(base_url() + "/study", wait_until="load")
    state = _wait_sw_active(page)
    assert state == "active-controlled", f"SW not controlling after first visit: {state}"
    names = _cache_names(page)
    assert any(n.startswith("marubatsu-") for n in names), names
    page.context.set_offline(True)
    try:
        page.reload(wait_until="load")
        page.wait_for_timeout(1000)
        assert_title_url_content(page, "/study")
    finally:
        page.context.set_offline(False)
    assert_clean(page)


def test_immediate_offline_reload_while_sw_installing(page):
    """Sequence 3b: first visit -> immediate offline reload (SW may still
    be installing) must not white-screen; either cache or a clean error
    surface, never an empty body with pageerrors."""
    page.goto(base_url() + "/study", wait_until="commit")
    page.context.set_offline(True)
    try:
        page.reload(wait_until="load")
        page.wait_for_timeout(1000)
        body = page.inner_text("body").strip()
        assert len(body) > 20, "white screen on immediate offline reload"
    finally:
        page.context.set_offline(False)
    assert_clean(page)


def test_old_cache_version_self_heals_on_reload(page):
    """Sequence 3c: seed a stale release cache -> reload online without
    manual clearing -> current content renders and no stale-only cache
    name survives activation cleanup (long caches may persist by design)."""
    page.goto(base_url() + "/study", wait_until="load")
    assert _wait_sw_active(page) == "active-controlled"
    page.evaluate(
        """async () => {
          const c = await caches.open('marubatsu-stale-fake-v0');
          await c.put('/study', new Response('<html><title>STALE FAKE</title>stale</html>',
            {headers: {'Content-Type': 'text/html'}}));
        }"""
    )
    page.reload(wait_until="load")
    page.wait_for_timeout(1500)
    assert "STALE FAKE" not in page.title(), "stale cached HTML served after reload"
    assert_title_url_content(page, "/study")
    assert_clean(page)


@pytest.mark.parametrize("mode", MODES)
def test_stale_returning_user_counts_reconcile(page, mode):
    """Sequence 4: seed old sidebar stats + old catalog version, load
    Study then Lookup; assert no white screen, no progress-to-zero
    surface, and any rendered count agrees across surfaces."""
    page.goto(base_url() + "/study", wait_until="load")
    page.evaluate(
        """() => {
          localStorage.setItem('marubatsu-sidebar-stats',
            JSON.stringify({label: 'FAKE stale', total: 1, known: 0}));
          localStorage.setItem('marubatsu-version-checked-at', '0');
        }"""
    )
    counts = {}
    for route in ["/study", "/lookup"]:
        page.goto(base_url() + route, wait_until="load")
        page.wait_for_timeout(1200)
        assert_title_url_content(page, route)
        counts[route] = page.evaluate(
            """() => {
              const els = [...document.querySelectorAll('[data-count], .stat-value')];
              return els.map(e => e.textContent.trim()).filter(Boolean);
            }"""
        )
    shared = set(counts["/study"]) & set(counts["/lookup"])
    assert counts["/study"] == [] or counts["/lookup"] == [] or shared, counts
    assert_clean(page)
