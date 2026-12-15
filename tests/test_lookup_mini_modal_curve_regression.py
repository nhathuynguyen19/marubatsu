"""Modal học mini tại chỗ trong Tra cứu (phương án A + đường cong quên).

Chủ tịch chọn 10:30 15/12/2026: bấm Học mở modal mini đúng từ bất kể bộ
lọc hàng đợi trang Học, không luyện viết, nút phụ Mở trang Học đầy đủ kèm
sửa deep-link ép đúng từ; sơ đồ đường cong quên (không trục mốc); chấm thật
FSRS dùng chung logic thẻ chính, nguồn lookup_mini_modal.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOOKUP = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend/tra-cuu.html").read_text(encoding="utf-8")
SCHEMAS = (ROOT / "app/schemas.py").read_text(encoding="utf-8")
SYNC_SVC = (ROOT / "app/services/sync.py").read_text(encoding="utf-8")
SYNC_JS = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")


def test_mini_modal_dialog_and_info_fields():
    for html in (LOOKUP, GENERATED):
        assert 'id="miniModal" role="dialog" aria-modal="true"' in html
        assert 'id="miniStatusDot"' in html
        for fid in ("miniInfoDifficulty", "miniInfoStability", "miniInfoDue",
                    "miniInfoLesson", "miniInfoLast", "miniInfoReps"):
            assert f'id="{fid}"' in html
        assert 'id="miniCurveSvg"' in html
        assert "Đường cong quên" in html
        assert "Trục mốc" not in html
        assert "Mở trang Học đầy đủ" in html


def test_study_button_opens_mini_not_navigate():
    assert "else if (act === 'study') openMiniModal(row, btn);" in LOOKUP
    assert "openMiniModal(row, opener)" in LOOKUP
    # Nút phụ mới chuyển trang Học đầy đủ
    assert "miniOpenFull" in LOOKUP
    assert "studyWord(miniRow)" in LOOKUP


def test_shared_fsrs_grade_module():
    asset = ROOT / "frontend/assets/fsrs-grade.js"
    assert asset.exists()
    js = asset.read_text(encoding="utf-8")
    assert "window.MarubatsuGrade" in js
    assert "0.40255" in js  # FSRS-5 weights dùng chung
    assert 'src="assets/fsrs-grade.js"' in LOOKUP
    assert 'src="assets/fsrs-grade.js"' in STUDY
    # Study delegating, không giữ bản FSRS riêng
    assert "MarubatsuGrade.localGradeResult" in STUDY
    assert "MarubatsuGrade.fsrsNext" in STUDY
    assert "var FSRS_W" not in STUDY


def test_grade_source_lookup_mini_modal_end_to_end():
    assert "lookup_mini_modal" in LOOKUP
    assert "source: e.source || null" in SYNC_JS
    assert 'source: Literal["study_card", "lookup_mini_modal"] | None = None' in SCHEMAS
    assert 'getattr(item, "source", None) or "sync"' in SYNC_SVC


def test_deep_link_word_forces_extra_word():
    # type=word: deepLinkWord phải được đặt để extraWord chèn ép vào deck
    assert "deepLinkWord = ws[j];" in STUDY


def test_curve_history_only_when_grade_history_live():
    assert "/study/grade-history" in LOOKUP
    assert "trạng thái hiện tại + dự kiến" in LOOKUP
    assert "ngưỡng nhớ 90%" in LOOKUP


def test_mini_modal_a11y_and_guest_minimal():
    assert "trapMiniModalTab" in LOOKUP
    assert "miniOpener.focus()" in LOOKUP
    assert "marubatsu-study-minimal-v1" in LOOKUP
    assert "lưu trên máy này" in LOOKUP
    assert "kanji-modal" in LOOKUP


def test_curve_first_grade_and_forgot_keeps_past():
    js = (ROOT / "frontend/assets/fsrs-grade.js").read_text(encoding="utf-8")
    assert "function curveSegments(entry, history, nowMs)" in js
    assert "Lần chấm đầu" in js
    assert "GIỮ toàn bộ đoạn quá khứ" in js
    assert 'kind: "past"' in js and 'kind: "current"' in js
    assert 'kind: "projected"' in js
    # Quên: reps về 0 trong logic dùng chung, lịch sử phiên được giữ để vẽ
    assert 'mastery = "forgotten"; reps = 0;' in js
    assert "miniSessionHistory" in LOOKUP
    assert "Lượt thuộc về 0 · lịch tính lại." in LOOKUP
