"""Regression Tra cuu nap dan (Chu tich de xuat 13/12/2026).

Exact-sequence khoa trong source:
1. Mo vao chi dung trang hien tai theo bo loc hien tai truoc
   (ingestSome co needMatches = currentPage * perPage, ngan sach ms).
2. Phan con lai nap ngam vao RAM theo lo (scheduleIngest/setTimeout).
3. Chi dung DOM lat cat trang hien tai, khong dung DOM toan bo tu.
4. Search khi nap ngam chua xong: hien "Dang tai du lieu tu vung..."
   ben duoi danh sach (#lookupMoreLoading), ket qua cap nhat theo lo,
   khong bao "khong tim thay" som (emptyState chi khi dataComplete).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")
GEN = (ROOT / "frontend/content-only/lookup.html").read_text(encoding="utf-8")


def test_first_page_built_before_background_ingest():
    assert "ingestSome(14, currentPage * perPage)" in SRC
    assert "scheduleIngest()" in SRC
    assert "INGEST_CHUNK = 250" in SRC
    assert "setTimeout(step, 16)" in SRC


def test_only_current_page_slice_in_dom():
    assert "var slice = rows.slice(start, start + perPage);" in SRC
    # Duong cu dung DOM toan bo roi an bot phai bien mat.
    assert "allWords.forEach(function(w){ frag.appendChild(makeRow(w)); });" not in SRC
    assert "list.querySelectorAll('.word-row').forEach(function(row){ row.classList.add('hidden'); });" not in SRC


def test_search_during_ingest_shows_loading_not_empty():
    assert 'id="lookupMoreLoading"' in SRC
    assert "Đang tải dữ liệu từ vựng…" in SRC
    assert "emptyState.classList.toggle('hidden', !(dataComplete && rows.length === 0));" in SRC
    assert "moreLoadingEl.classList.toggle('hidden', dataComplete || !dataLoaded);" in SRC
    # Moi lo nap xong phai ve lai de ket qua search cap nhat khi den.
    assert "applyFilter();\n        ingestTimer = setTimeout(step, 16);" in SRC


def test_filter_runs_on_ram_data_with_precomputed_search():
    assert "function filteredWords()" in SRC
    assert "allWords.filter(function(w){ return wordMatches(w, q); })" in SRC
    assert "search: window.MarubatsuSearch.searchText(" in SRC


def test_generated_lookup_has_progressive_loading():
    assert 'id="lookupMoreLoading"' in GEN
    assert "scheduleIngest" in GEN
