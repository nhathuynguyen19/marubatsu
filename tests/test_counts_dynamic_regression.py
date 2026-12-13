"""Regression counts dong tu database (Chu tich chot 13/12/2026).

Khoa: moi cho dem tu vung/bai/ngu phap/kanji/chu net/kien thuc nen
tren Home + /gioi-thieu la span[data-count] dien tu mot nguon duy
nhat GET /sync/version (backend cache RAM truoc database), client
giu cache may marubatsu-counts-v1 render truoc/offline, chi cap nhat
khi catalog_version/count doi; SEO description/OG/JSON-LD nhan
counts tu cache backend, thieu cache thi bo so; anh OG khong so.
Khong ghi cung so dich (2.998/2.991/2.990/2.984...) o bat ky dau.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "frontend/src/content/home/index.html"
GT = ROOT / "frontend/src/content/gioi-thieu/index.html"
OFFLINE = ROOT / "frontend/assets/offline-data.js"
SEO = ROOT / "app/seo.py"

STALE = ("2.998", "2.991", "2.990", "2.987", "2.984", "2.368")


def test_no_hardcoded_counts_home_gioi_thieu_seo():
    for path in (HOME, GT, SEO):
        text = path.read_text(encoding="utf-8")
        for token in STALE:
            assert token not in text, (path, token)


def test_data_count_placeholders_all_groups():
    home = HOME.read_text(encoding="utf-8")
    gt = GT.read_text(encoding="utf-8")
    for key in ("courses", "lessons", "words", "grammar_points",
                "kanji", "written_characters", "foundations"):
        assert f'data-count="{key}"' in home, key
    for key in ("courses", "lessons", "words", "grammar_points",
                "kanji", "written_characters", "foundations"):
        assert f'data-count="{key}"' in gt, key
    # placeholder giu cho, khong so gia
    assert 'data-count="words">…<' in home
    assert 'data-count="words">…<' in gt


def test_home_stats_detach_data_count():
    """Buoi do/den han: homeStatDue/Known la tien do ca nhan, counts
    render khong duoc ghi de sau khi stats() chay."""
    home = HOME.read_text(encoding="utf-8")
    assert 'removeAttribute("data-count")' in home


def test_offline_data_counts_cache_version_offline():
    js = OFFLINE.read_text(encoding="utf-8")
    # cache may + render truoc, cap nhat khi version/count doi
    assert "marubatsu-counts-v1" in js
    assert "seedCountsFromVersion" in js
    assert "catalog_version" in js
    # du 8 nhom, gom kanji/foundations/written_characters
    for group in ("courses", "lessons", "words", "occurrences",
                  "grammar_points", "kanji", "foundations",
                  "written_characters"):
        assert f"'{group}'" in js, group
    # tab-shell thay content -> MutationObserver dien counts trang moi
    assert "MutationObserver" in js
    assert "renderCounts" in js
    # dinh dang so Viet Nam 2.984
    assert "formatCount" in js


def test_seo_description_dynamic_counts():
    from app.seo import gioi_thieu_description, seo_head_tags

    counts = {"lessons": 74, "words": 2984, "grammar_points": 151,
              "kanji": 891, "written_characters": 1039}
    desc = gioi_thieu_description(counts)
    assert "74 bài, 2.984 từ, 151 điểm ngữ pháp, 891 kanji" in desc
    assert "1.039 chữ" in desc
    # doi counts -> doi mo ta, khong so cung
    counts["words"] = 3001
    assert "3.001 từ" in gioi_thieu_description(counts)
    # thieu cache -> bo so, khong so cu
    fallback = gioi_thieu_description(None)
    for token in STALE + ("74 bài", "151", "891"):
        assert token not in fallback, token
    tags = seo_head_tags("/gioi-thieu", counts=counts).decode()
    assert "3.001 từ" in tags  # description + og + twitter + JSON-LD
    assert tags.count("3.001 từ") >= 3
    # anh OG moi khong chua counts
    assert "og-gioi-thieu-1200x630-e28658fa.png" in tags
    assert (ROOT / "frontend/assets/img/og-gioi-thieu-1200x630-e28658fa.png").is_file()
