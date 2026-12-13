"""Regression Ngu phap nap ngam RAM (Chu tich de xuat 13/12/2026).

Exact-sequence khoa trong source:
1. Mo vao chi hydrate du 20 the khop bo loc hien tai de ve ngay
   (ngan sach ~14ms), khong hydrate toan bo 320 diem truoc khi ve.
2. Phan con lai nap ngam vao RAM theo lo 40/16ms, moi lo ve lai lat
   cat nen ket qua tim/loc cap nhat khi du lieu den.
3. Tim/loc luc chua nap xong: hien "Dang tai du lieu ngu phap..."
   ben duoi danh sach (#grammarMoreLoading), khong bao thieu som
   (grammarEmpty chi khi grammarDataReady).
4. Chi dung DOM lat cat visibleCount (Xem them +20 giu nguyen).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/grammar/index.html").read_text(encoding="utf-8")
GEN = (ROOT / "frontend/content-only/grammar.html").read_text(encoding="utf-8")


def test_first_20_matching_hydrated_before_background():
    assert "function startProgressive(descriptors)" in SRC
    assert "if (matched >= visibleCount) break;" in SRC
    assert "if (now - t0 > 14) break;" in SRC
    assert "scheduleHydrate();" in SRC


def test_background_hydrate_batches_rerender():
    assert "hydrateBatch(40);" in SRC
    assert "renderCards();\n      scheduleHydrate();" in SRC
    assert "if (hydratedCount >= rawPoints.length) grammarDataReady = true;" in SRC


def test_search_during_load_shows_loading_not_empty():
    assert 'id="grammarMoreLoading"' in SRC
    assert "Đang tải dữ liệu ngữ pháp…" in SRC
    assert "moreLoading.classList.toggle('hidden', grammarDataReady);" in SRC
    assert "var loading = !grammarLoading.classList.contains('hidden') || !grammarDataReady;" in SRC
    assert "grammarEmpty.classList.toggle('hidden', shown.length > 0 || loading);" in SRC


def test_only_visible_slice_in_dom_and_search_fields_cached():
    assert "shown = shown.slice(0, visibleCount);" in SRC
    assert "p._searchFields = [" in SRC
    assert "matchesFields(currentQuery, p._searchFields" in SRC


def test_generated_grammar_has_progressive_loading():
    assert 'id="grammarMoreLoading"' in GEN
    assert "startProgressive" in GEN
