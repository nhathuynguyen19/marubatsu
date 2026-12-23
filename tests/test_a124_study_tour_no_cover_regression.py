"""A124/A125: Study first-entry tour card must not cover highlighted target.

Reproduced guest clean state 390x844/768x1024/1440x900 light+dark:
step 2 (bookGrid, mobile), step 6 (#todayStats with Settings panel open,
all sizes) and step 9 (writeGrid) had card/spot overlap up to ~68k px2.
Fix: cap spotlight height/bottom so card fits below it, scroll tall
targets to top, step 6 opens Thông tin and targets the stats grid.
Guide wording updated to current UI (Chọn nhiều, Học →/✕, Thứ tự học,
50-50/Tiếp › short labels, Quên for previously-known words).
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]


def test_no_cover_positioning_src_and_generated():
    for f in FILES:
        text = f.read_text(encoding="utf-8")
        assert "maxSpotH" in text, f
        assert "maxSpotBottom" in text, f
        assert "er.height > window.innerHeight * 0.55" in text, f


def test_step6_targets_stats_grid_with_info_panel():
    for f in FILES:
        text = f.read_text(encoding="utf-8")
        assert 'setTopCardPanel("info"); var k = $("statKnown")' in text, f
        assert '{ sel: "#todayStats",' not in text, f


def test_guide_wording_matches_current_ui():
    for f in FILES:
        text = f.read_text(encoding="utf-8")
        assert 'title: "Thứ tự học"' in text, f
        assert 'title: "Hàng đợi"' not in text, f
        assert "bấm “Chọn nhiều” dưới kệ sách" in text, f
        assert "“Học →”" in text, f
        assert "“Tiếp ›”" in text, f
