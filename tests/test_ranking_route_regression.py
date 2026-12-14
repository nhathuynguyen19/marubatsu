"""Regression route Xếp hạng (cây fix-ranking-route cũ).

Lỗi gốc 11/12: API JSON đăng ký ở ``GET /ranking`` nên che trang
Xếp hạng. Bản tiến hóa hiện tại tách rõ trang ``/ranking`` và API
``/ranking/data``; không hồi sinh đường cũ ``/api/ranking``.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RANKING_SRC = (
    ROOT / "frontend/src/content/ranking/index.html"
).read_text(encoding="utf-8")
RANKING_ROUTER = (ROOT / "app/routers/ranking.py").read_text(
    encoding="utf-8"
)
FRONTEND_ROUTER = (ROOT / "app/frontend.py").read_text(
    encoding="utf-8"
)


def test_ranking_page_route_is_separate_from_data_api():
    assert '"/ranking": "xep-hang.html"' in FRONTEND_ROUTER
    assert '@router.get("/ranking/data"' in RANKING_ROUTER
    assert '@router.get("/ranking"' not in RANKING_ROUTER
    assert 'prefix="/api"' not in RANKING_ROUTER
    assert RANKING_SRC.count("/ranking/data?limit=100&period=all") == 1
    assert "/api/ranking" not in RANKING_SRC
    assert "fetch('/ranking?" not in RANKING_SRC
    assert 'fetch("/ranking?' not in RANKING_SRC


def test_ranking_page_not_shadowed_by_api_exact_sequence():
    """Mở trang trước, rồi kiểm OpenAPI: trang HTML, API ở /data."""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app, raise_server_exceptions=False) as client:
        page = client.get("/ranking")
        assert page.status_code == 200
        assert "text/html" in page.headers["content-type"]
        assert "Xếp hạng" in page.text
        assert "/ranking/data?limit=100&period=all" in page.text
        assert "/api/ranking" not in page.text

        openapi = client.get("/openapi.json")
        assert openapi.status_code == 200
        paths = openapi.json()["paths"]
        assert "/ranking/data" in paths
        assert "/ranking" not in paths
        assert "/api/ranking" not in paths
