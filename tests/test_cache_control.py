"""Cache-Control asset tĩnh."""

from app.security_headers import cache_control_for


def test_cache_control_static():
    assert "immutable" in cache_control_for("/assets/app-1234abcd.js")
    assert cache_control_for("/assets/auth.js") == "public, max-age=86400"
    assert cache_control_for("/index.html") == "no-cache"
    assert cache_control_for("/catalog/full") == "no-store"
