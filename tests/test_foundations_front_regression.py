"""Regression PR #262 tren V27: list nhe, detail rieng, nhom that.

V27 seed dung group_name rieng cho 15 nhom va API list nhe khong co
content/example. UI khong duoc ep moi muc ve 4 loai mau, khong tai
content trong list, va mo modal moi goi detail.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/foundations/index.html",
    ROOT / "frontend/kien-thuc-nen.html",
    ROOT / "frontend/content-only/foundations.html",
]


def test_foundations_v27_light_list_detail_and_real_groups():
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        assert "/catalog/foundations?light=true" in text, path
        assert "/catalog/foundations/' + encodeURIComponent(item.id)" in text, path
        assert "function rebuildGroupMenu()" in text, path
        assert "raw.slug || raw.summary" in text, path
        assert "raw.search_keywords" in text, path
        assert "sortOrder" in text, path
        assert 'id="foundationsGrid"' in text, path
        assert 'id="foundationModal"' in text, path
