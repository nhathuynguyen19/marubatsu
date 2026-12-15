"""Gọn modal học mini Tra cứu (Chủ tịch lệnh code 20:45 15/12/2026).

Thẻ từ + nút chấm cố định dưới, một dòng trạng thái ngắn, bốn số nhỏ
một hàng, biểu đồ thấp, chi tiết sau Xem thêm, mobile không cuộn để
thấy từ/chấm; giữ FSRS/chấm/kanji/a11y/Minimal.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOOKUP = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend/tra-cuu.html").read_text(encoding="utf-8")
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def test_compact_structure_word_grades_before_stats_chart():
    for html in (LOOKUP, GENERATED):
        assert 'id="miniStatusLine"' in html
        assert 'id="miniMore"' in html and ">Xem thêm<" in html
        # Thẻ từ và hàng chấm đứng trước thống kê/biểu đồ trong DOM.
        assert html.index('id="miniWord"') < html.index('class="mini-grades"')
        assert html.index('class="mini-grades"') < html.index('class="mini-info"')
        assert html.index('class="mini-info"') < html.index('class="mini-sched"')
        assert html.index('class="mini-sched"') < html.index('id="miniMore"')


def test_four_stats_one_row_details_behind_more():
    for html in (LOOKUP, GENERATED):
        assert "grid-template-columns:repeat(4,1fr)" in html
        info = html.split('class="mini-info"', 1)[1].split('class="mini-sched"', 1)[0]
        for fid in ("miniInfoDifficulty", "miniInfoStability",
                    "miniInfoDue", "miniInfoReps"):
            assert f'id="{fid}"' in info
        assert 'id="miniInfoLesson"' not in info
        assert 'id="miniInfoLast"' not in info
        more = html.split('id="miniMore"', 1)[1].split('id="miniOpenFull"', 1)[0]
        assert 'id="miniInfoLesson"' in more
        assert 'id="miniInfoLast"' in more
        assert 'id="miniGradeNote"' in more
        assert 'id="miniGuestNote"' in more


def test_grades_sticky_bottom_and_chart_lower():
    assert ".mini-grades { position:sticky; bottom:0;" in LOOKUP
    assert "var W = 340, H = 118," in LOOKUP
    # Không còn giải thích dài ngoài Xem thêm / toast dài.
    assert "Đóng modal sẽ về đúng dòng" not in LOOKUP
    assert "<small>ôn lại sớm</small>" not in LOOKUP


def test_status_line_and_minimal_a11y():
    assert "miniStatusLine" in LOOKUP.split("function renderMini()", 1)[1]
    assert 'aria-describedby="miniStatusLine"' in LOOKUP
    assert "marubatsu-study-minimal-v1" in LOOKUP
    assert "miniSched" in LOOKUP  # Minimal ẩn biểu đồ/chi tiết
    assert "trapMiniModalTab" in LOOKUP
    assert "lookup_mini_modal" in LOOKUP


def test_ci_wiring():
    assert "tests/test_lookup_mini_modal_compact_regression.py" in CI
