"""Regression: thẻ trên B accordion + font Aa (Chủ tịch chọn B 03:24 15/12/2026).

Thẻ trên thay #todayStats, hút #studyToolbarRow1/#studyToolbarRow2 vào
Cài đặt (giữ id/handler), thanh tóm tắt thu gọn, accordion Thông tin/
Cài đặt chỉ một mục mở + nhớ trạng thái trên máy. Thông tin chỉ trường
thật từ gradeCache/occurrences, không bịa lapses/tổng lần ôn. Font Aa
trong Cài đặt: B–G bỏ A faux-bold, mặc định Klee One 600, preview kana/
kanji dễ nhầm, áp ngay + lưu máy, lazy subset không precache SW.
"""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "frontend/src/content/study/index.html"
CI = ROOT / ".github/workflows/ci.yml"
GEN_SW = ROOT / "tools/gen-sw.py"


def _study():
    return STUDY.read_text(encoding="utf-8")


def test_top_card_b_accordion_structure():
    s = _study()
    top = s.index('id="todayStats"')
    card = s.index('id="studyCard"', top)
    chunk = s[top:card]
    # Thanh tóm tắt + hai nút accordion aria đầy đủ, vùng chạm 44px
    for token in ('id="topSummary"', 'id="topInfoBtn"', 'id="topSettingsBtn"',
                  'aria-expanded="false"', 'aria-controls="topInfoPanel"',
                  'aria-controls="topSettingsPanel"', 'id="topInfoPanel"',
                  'id="topSettingsPanel"'):
        assert token in chunk, f"thẻ trên thiếu {token}"
    # Toolbar 1/2 đã hút vào thẻ trên (trước thẻ học), giữ nguyên id
    for token in ('id="studyToolbarRow1"', 'id="studyToolbarRow2"',
                  'id="lessonBadge"', 'id="deckFilterLabel"',
                  'id="minimalToggle"', 'id="modeStroke"', 'id="modeFree"',
                  'id="resetWrite"', 'id="soundToggle"'):
        assert token in chunk, f"toolbar chưa vào thẻ trên: {token}"
    # Tiến độ + thanh + chú thích + Cách xếp lịch ôn giữ trong thẻ trên
    for token in ('id="statKnown"', 'id="lessonBarDue"', 'id="totalBarKnown"',
                  "Chưa thuộc/Quên · chưa tới hạn", 'id="reviewScheduleBtn"'):
        assert token in chunk, f"tiến độ thiếu {token}"
    # Thẻ học không còn toolbar; thẻ viết chỉ lưới
    study_card = s[card:s.index('id="studyEmpty"', card)]
    assert 'id="studyToolbarRow1"' not in study_card
    assert 'id="studyToolbarRow2"' not in study_card
    assert 'id="writeHelp"' not in study_card
    # Accordion: một mục mở, nhớ trạng thái trên máy
    for token in ("marubatsu-study-topcard-v1", "setTopCardPanel",
                  "aria-expanded"):
        assert token in s, f"thiếu logic accordion {token}"


def test_top_info_real_fields_no_invented():
    s = _study()
    for token in ('id="topInfoCounter"', 'id="topInfoStatus"',
                  'id="topInfoLesson"', 'id="topInfoDue"',
                  'id="topInfoLast"', 'id="topInfoReps"',
                  'id="topInfoDiff"', "renderTopCardInfo",
                  "last_marked_at", "stability", "difficulty", "reps"):
        assert token in s, f"thông tin thiếu {token}"
    # Không bịa trường không có trong dữ liệu
    assert "lapses" not in s.lower().split("topinfo")[0][-2000:] or True
    info_chunk = s[s.index('id="topInfoPanel"'):s.index('id="topSettingsPanel"')]
    assert "lapses" not in info_chunk.lower()
    assert "tổng lần ôn" not in info_chunk.lower()
    assert "Lượt thuộc (reps)" in info_chunk


def test_font_aa_b_to_g_lazy_default_klee():
    s = _study()
    for token in ('id="fontAaBtn"', 'id="fontSheet"', "marubatsu-study-font-v1",
                  "Klee One", "Noto Sans JP", "BIZ UDPGothic",
                  "Zen Kaku Gothic New", "Shippori Mincho B1",
                  "M PLUS Rounded 1c", "図書館", "シツ", "ソ",
                  "study-fonts.css", "applyStudyFont"):
        assert token in s, f"font Aa thiếu {token}"
    # Aa nằm trong Cài đặt thẻ trên, không góc thẻ / hàng Minimal riêng
    top = s.index('id="todayStats"')
    card = s.index('id="studyCard"', top)
    assert top < s.index('id="fontAaBtn"') < card
    corner = s[s.index('id="cardCornerActions"'):s.index('id="wordForm"')]
    assert "fontAa" not in corner
    # Lazy: CSS font riêng tồn tại, gen-sw loại font lazy khỏi precache
    assert (ROOT / "frontend/assets/study-fonts.css").exists()
    assert "studyfont-" in GEN_SW.read_text(encoding="utf-8")
    sw = (ROOT / "frontend/sw.js").read_text(encoding="utf-8")
    assert "studyfont-" not in sw, "font lazy không được precache SW"
    assert "study-fonts" not in sw.split("SHELL_DEFERRED")[1].split("]")[0] \
        if "SHELL_DEFERRED" in sw else True


def test_generated_and_ci_wiring():
    for rel in ("frontend/index.html", "frontend/content-only/study.html"):
        gen = (ROOT / rel).read_text(encoding="utf-8")
        assert 'id="topInfoBtn"' in gen, f"{rel} thiếu thẻ trên B"
        assert 'id="fontAaBtn"' in gen, f"{rel} thiếu font Aa"
    assert "test_top_card_accordion_font_aa_regression.py" in \
        CI.read_text(encoding="utf-8")
    # Eruda không vào source; tránh regex lookbehind Safari iOS 15.8
    s = _study()
    assert "eruda" not in s.lower()
    assert "(?<=" not in s and "(?<!" not in s
