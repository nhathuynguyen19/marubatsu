"""Stage-0 QA harness (A113 slice 1).

Exact-sequence Playwright checks at three sizes x light/dark/Minimal.
Runs only when MARUBATSU_E2E_BASE_URL points at a dev/live server and
Playwright is installed; otherwise the browser specs skip with a stated
reason (never silently pass). Fixture/matrix integrity tests always run.
Fake data only; never the President's progress or a real account.
"""
import json
import os
from pathlib import Path

import pytest

SIZES = {
    "mobile-390": {"width": 390, "height": 844},
    "tablet-768": {"width": 768, "height": 1024},
    "desktop-1440": {"width": 1440, "height": 900},
}
MODES = ["light", "dark", "minimal"]
ROUTES = ["/study", "/lookup", "/grammar", "/ranking", "/study"]

FIXTURE = Path(__file__).parent / "fixtures" / "fake-account-states.json"


def load_fixtures():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def base_url():
    return os.environ.get("MARUBATSU_E2E_BASE_URL", "").rstrip("/")


@pytest.fixture(scope="session")
def browser():
    if not base_url():
        pytest.skip("MARUBATSU_E2E_BASE_URL not set; browser specs not run")
    pw = pytest.importorskip("playwright.sync_api", reason="playwright not installed")
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(params=list(SIZES.items()), ids=list(SIZES))
def page(browser, request):
    name, viewport = request.param
    ctx = browser.new_context(viewport=viewport, ignore_https_errors=True)
    pg = ctx.new_page()
    pg._qa_size_name = name
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg._qa_pageerrors = errors
    yield pg
    ctx.close()


def assert_clean(page):
    assert page._qa_pageerrors == [], page._qa_pageerrors
    overflow = page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    assert overflow <= 1, f"horizontal overflow {overflow}px at {page._qa_size_name}"


def assert_title_url_content(page, route):
    assert route in page.url, page.url
    assert page.title(), "empty title"
    body = page.inner_text("body").strip()
    assert len(body) > 20, f"suspiciously empty content on {route}"
