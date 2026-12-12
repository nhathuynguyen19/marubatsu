"""Regression Kanji: dữ liệu thật + phân trang giữ tìm/lọc.

Chủ tịch báo 12/12/2026 mục Kanji còn dữ liệu tạm/chữ nội bộ và yêu cầu
bổ sung phân trang mobile/tablet/desktop. API thật /catalog/kanji đã có
891 chữ; trang không được hiện 14 chữ mẫu trong lúc chờ, không hiện chữ
nội bộ, và chỉ dựng một trang dòng sau khi tìm/lọc toàn bộ tập.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KANJI_FILES = [
    ROOT / "frontend/src/content/kanji/index.html",
    ROOT / "frontend/kanji.html",
    ROOT / "frontend/content-only/kanji.html",
]


def test_kanji_has_no_sample_or_internal_copy():
    forbidden = [
        "KANJI_SAMPLE",
        "kanjiSampleBanner",
        "14 chữ mẫu",
        "Dữ liệu mẫu",
        "chưa nối API",
        "Đang chờ API từ phòng Backend",
        "kanjidic2",
        "dữ liệu seed",
    ]
    for path in KANJI_FILES:
        text = path.read_text(encoding="utf-8")
        for phrase in forbidden:
            assert phrase not in text, (path, phrase)
        assert "Đang tải dữ liệu Kanji" in text, path
        assert "Không tải được dữ liệu Kanji" in text, path
        assert 'id="kanjiRetry"' in text, path
        assert "/catalog/kanji" in text, path


def test_kanji_pagination_controls_and_slice():
    for path in KANJI_FILES:
        text = path.read_text(encoding="utf-8")
        for element_id in (
            "kanjiPagination",
            "kanjiPerPage",
            "kanjiPageInfo",
            "kanjiFirstPage",
            "kanjiPrevPage",
            "kanjiPageNumbers",
            "kanjiNextPage",
            "kanjiLastPage",
        ):
            assert f'id="{element_id}"' in text, (path, element_id)
        assert '<option value="20" selected>20 chữ/trang</option>' in text, path
        assert "var perPage = 20;" in text, path
        assert "rows.slice(start, start + perPage)" in text, path
        assert "pageRows.forEach" in text, path
        assert "rows.forEach(function (k) { list.appendChild(makeRow(k)); })" not in text, path


def test_kanji_search_filter_and_page_size_reset_to_first_page():
    src = KANJI_FILES[0].read_text(encoding="utf-8")
    assert "searchInput.addEventListener('input', function () { currentPage = 1; render(); })" in src
    assert "onPick(t);\n      currentPage = 1;" in src
    assert "perPageSelect.addEventListener('change'" in src
    assert "perPage = parseInt(perPageSelect.value, 10) || 20;\n    currentPage = 1;" in src
    # Lọc toàn bộ tập trước, phân trang sau.
    assert "var rows = dataLoaded ? filtered() : [];" in src
    assert "Math.ceil(rows.length / perPage)" in src


def test_kanji_api_pagination_and_sidebar_clean():
    """API limit/offset + tong X-Total-Count; sidebar khong chu noi bo."""
    for path in KANJI_FILES:
        text = path.read_text(encoding="utf-8")
        # 1000/luot: 891 chu xong 1 request; 200/luot tuan tu 5
        # request, moi request server tinh lai toan tap 2-5 giay,
        # QA live 12/12/2026 cho 12 giay van dang tai.
        assert "/catalog/kanji?limit=1000&offset=" in text, path
        assert "/catalog/kanji?limit=200&offset=" not in text, path
        assert "X-Total-Count" in text, path
    for path in [
        ROOT / "frontend/src/partials/sidebar.html",
        ROOT / "frontend/kanji.html",
    ]:
        text = path.read_text(encoding="utf-8")
        assert "phòng Backend" not in text, path
        assert "bàn giao API" not in text, path
