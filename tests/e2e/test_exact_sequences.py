"""Exact-sequence matrix, slice 1: rapid navigation + grading.
Follow-on slices (same open code task, disjoint PRs): cache/version/offline/SW,
stale returning, two-tab/two-client, logout/login switch, modal stacking,
chatbot stream/scroll. Known audited failures must fail here or be filed as
separate bug tasks; no silent quarantine.
"""
import pytest

from tests.e2e.conftest import MODES, ROUTES, SIZES, assert_clean, assert_title_url_content, base_url, load_fixtures


def test_matrix_and_fixtures_integrity():
    assert SIZES == {
        "mobile-390": {"width": 390, "height": 844},
        "tablet-768": {"width": 768, "height": 1024},
        "desktop-1440": {"width": 1440, "height": 900},
    }
    assert MODES == ["light", "dark", "minimal"]
    fx = load_fixtures()
    assert "FAKE" in fx["label"]
    for state in ["guest_fresh", "guest_with_progress", "logged_in_trusted",
                  "logged_in_untrusted", "returning_stale_cache",
                  "second_account_same_device"]:
        assert state in fx["account_states"]
    assert set(fx["grade_mix"]) == {"never_known", "known", "not_known",
                                     "half", "forgotten", "due"}


@pytest.mark.parametrize("mode", MODES)
def test_rapid_navigation_back_forward_deep_link(page, mode):
    for route in ROUTES * 4:  # 20 rapid switches
        page.goto(base_url() + route, wait_until="commit")
        page.wait_for_timeout(150)
        assert_title_url_content(page, route)
    page.go_back(); page.wait_for_timeout(300)
    page.go_forward(); page.wait_for_timeout(300)
    for route in ["/study", "/lookup", "/ranking"]:
        page.goto(base_url() + route, wait_until="load")
        page.reload(wait_until="load")
        assert_title_url_content(page, route)
    assert_clean(page)


def test_grading_alternation_and_next(page):
    page.goto(base_url() + "/study", wait_until="load")
    page.wait_for_timeout(1000)
    # Next is always visible/clickable, even before grading.
    nxt = page.locator("#nextWord")
    if nxt.count() == 0:
        pytest.fail("#nextWord missing on Study (audited invariant)")
    for _ in range(3):
        nxt.first.click(); page.wait_for_timeout(300)
    # Alternate grade buttons when present; card must stay consistent.
    for grade in ["Chưa thuộc", "Thuộc 50-50", "Đã thuộc"]:
        btn = page.locator(f".grade-btn[data-grade='{grade}']")
        if btn.count() and btn.first.is_visible():
            btn.first.click(); page.wait_for_timeout(1200)
    assert_clean(page)
