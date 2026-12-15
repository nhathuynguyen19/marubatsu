"""Regression: thẻ viết sạch + chấm trạng thái/Nghe/Copy + padding trên
chữ + khoảng hở #requeueNote (Chủ tịch chốt 09:29–09:31 15/12/2026).

Trình tự: mở Học -> hàng trong suốt góc trên thẻ học (chấm trái không
chữ, Nghe rồi Copy ngoài cùng phải, ngoài vùng chữ) -> chấm từng trạng
thái/qua từ/reload chấm đổi màu+nhãn truy cập -> thẻ viết chỉ còn lưới
-> Minimal. Khóa source + generated, gắn CI.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]
CI = ROOT / ".github/workflows/ci.yml"


def _texts():
    return [(f, f.read_text(encoding="utf-8")) for f in FILES]


def test_write_card_clean_only_grid():
    for f, s in _texts():
        # Phần tử thừa không quay lại (dòng nối/tiêu đề/chip/ghi chú tải)
        for token in ('id="writeLinkNote"', 'id="writeCardTitle"',
                      'id="writeWordChip"', 'id="firstLoadNote"',
                      "Cùng một từ với thẻ học ở trên",
                      "Chỉ tải đầy đủ lần đầu"):
            assert token not in s, (f, token)
        # Tên vùng cho trình đọc màn hình + status báo lỗi còn, role=status
        assert 'aria-label="Luyện viết"' in s, f
        assert 'id="writeStatus" data-notify-dismissible role="status"' in s, f
        # Lưới bỏ mt-5, padding thẻ viết 12px
        assert '<div id="writeGrid">' in s, f
        assert "#writeCol { min-width: 0; margin-top: 14px; padding: 12px" in s, f
        # Minimal vẫn ẩn thẻ viết
        assert "body.study-minimal #writeCol { display: none; }" in s, f


def test_status_dot_row_transparent_order_and_colors():
    for f, s in _texts():
        row = s.index('id="cardCornerActions"')
        dot = s.index('id="statusDot"', row)
        listen = s.index('id="listenBtn"', row)
        copy_btn = s.index('id="copyWordBtn"', row)
        word = s.index('id="wordForm"', row)
        assert row < dot < listen < copy_btn < word, f
        # Một Copy duy nhất, chấm không chữ, role img + nhãn truy cập
        assert s.count('id="copyWordBtn"') == 1, f
        assert 'id="statusDot" class="status-dot status-dot--none" role="img"' in s, f
        assert 'aria-label="Chưa chấm" title="Chưa chấm"></span>' in s, f
        # Hàng trong suốt: không viền/nền/khung/shadow, trong luồng trên chữ
        assert ("#cardCornerActions { display: flex; flex-direction: row; "
                "flex-wrap: nowrap; align-items: center; gap: 2px; "
                "height: 44px; background: transparent; border: none; "
                "box-shadow: none; }") in s, f
        # Màu chấm theo token trạng thái hiện hành, sáng/tối
        for token in (".status-dot--none { background-color: #6B7280; }",
                      ".status-dot--good { background-color: #16A34A; }",
                      ".status-dot--due { background-color: #075985; }",
                      ".status-dot--half { background-color: #EAB308; }",
                      ".status-dot--bad { background-color: #B91C1C; }",
                      ".status-dot--forgotten { background-color: #7E22CE; }",
                      ".dark .status-dot--due { background-color: #7DD3FC; }",
                      ".dark .status-dot--forgotten { background-color: #D8B4FE; }"):
            assert token in s, (f, token)
        # Cập nhật chấm trong setGradeStatus theo đúng nhãn chi tiết
        assert "status-dot--" in s.split("function setGradeStatus")[1][:1600], f
        for label in ("Đến hạn", "Thuộc 50-50 · Đến hạn",
                      "Chưa thuộc · Đến hạn", "Đã quên", "Chưa chấm"):
            assert label in s, (f, label)


def test_word_padding_reduced_row_above_word():
    for f, s in _texts():
        # Padding-top hàng chữ 48px -> 2px mọi cỡ (hàng trên chiếm 44px riêng)
        assert ".word-form-row { padding: 2px 12px 0;" in s, f
        assert "padding: 48px 12px 0" not in s, f
        assert ".word-form-row { padding: 0 96px; }" not in s, f
        # Bù khoảng trên thẻ: grid margin 20 -> 0, card padding-top gọn
        assert "#studyMainGrid { display: block; margin-top: 0; }" in s, f
        assert "#studyCard { scroll-margin-top: 76px; margin-top: 6px; padding-top: 10px;" in s, f
        # Minimal: mặt chữ không còn padding-top thừa
        assert "body.study-minimal #wordFace { text-align: center; padding: 0 8px 8px;" in s, f


def test_requeue_note_gap_reduced_live_region_kept():
    for f, s in _texts():
        assert ("#requeueNote { min-height: 18px; margin-top: 2px; "
                "font-size: 13px;") in s, f
        assert "line-height: 18px;" in s, f
        assert "@media (max-width: 1023px) { #requeueNote { min-height: 36px; } }" in s, f
        assert "#requeueBarWrap { height: 5px; border-radius: 999px; margin-top: 6px;" in s, f
        assert 'id="requeueNote" data-notify-dismissible role="status" aria-live="polite"' in s, f


def test_regression_wired_into_ci():
    ci = CI.read_text(encoding="utf-8")
    assert "tests/test_write_clean_status_dot_regression.py" in ci


def test_review_schedule_below_top_card_not_in_info():
    for f, s in _texts():
        assert s.count('id="reviewScheduleBtn"') == 1, f
        info = s[s.index('id="topInfoPanel"'):s.index('id="topSettingsPanel"')]
        assert 'id="reviewScheduleBtn"' not in info, f
        top_end = s.index('id="topSettingsPanel"')
        btn = s.index('id="reviewScheduleBtn"')
        card = s.index('id="studyCard"')
        assert top_end < btn < card, f
        # Minimal giu an, vung cham 44, backdrop margin 0 phu viewport
        assert "body.study-minimal #reviewScheduleBtn { display: none; }" in s, f
        assert "min-height: 44px; margin-top: 6px;" in s, f
        assert "#reviewScheduleModal { position: fixed; inset: 0; margin: 0; z-index: 95;" in s, f
        assert 'aria-haspopup="dialog"' in s and 'aria-controls="reviewScheduleModal"' in s, f
