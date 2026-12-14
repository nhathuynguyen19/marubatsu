"""Regression: “Cách xếp lịch ôn” chỉ phương án B (Chủ tịch chọn 00:58 15/12/2026).

Chỉ dòng nhỏ “Cách xếp lịch ôn ›” dưới thanh tiến độ trong thẻ
#todayStats trang Học mở modal nội dung gọn đúng mock đã sửa.
KHÔNG A dấu ? cạnh Đến hạn, KHÔNG Home, KHÔNG Minimal riêng,
KHÔNG C dropdown Hàng đợi. Không đổi FSRS/hàng đợi/số liệu.
Accessibility: aria-haspopup/expanded, dialog aria-modal/labelledby/
describedby, focus nút đóng, Tab trap, Escape/chạm nền đóng, trả
focus, khóa cuộn nền, reduced-motion tắt animation.
"""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "frontend/src/content/study/index.html"
HOME = ROOT / "frontend/src/content/home/index.html"
CI = ROOT / ".github/workflows/ci.yml"

MODAL_TEXT = (
    "Mỗi từ được hẹn gặp lại khi trí nhớ bắt đầu phai, nhưng chưa quên hẳn.",
    "Nhớ chắc",
    "Lần ôn tiếp theo được đẩy xa hơn",
    "Chưa chắc",
    "quay lại sớm hơn",
    "Không phải khoản nợ",
    "không phải học lại từ đầu",
    "không cần xử lý hết trong một lần",
    "Lúc mới học, nhiều từ đến hạn là bình thường",
    "Đã hiểu",
)


def test_b_link_under_progress_opens_modal_no_question_mark():
    study = STUDY.read_text(encoding="utf-8")
    # Dòng B nằm trong #todayStats, sau chú thích màu (dưới thanh tiến độ)
    stats = study.index('id="todayStats"')
    legend = study.index("Chưa thuộc/Quên · chưa tới hạn", stats)
    btn = study.index('id="reviewScheduleBtn"', stats)
    card = study.index('id="studyCard"', stats)
    assert legend < btn < card, "dòng B phải dưới thanh tiến độ/chú thích, trong thẻ tiến độ"
    assert "Cách xếp lịch ôn" in study[btn:btn + 400]
    assert 'aria-haspopup="dialog"' in study[btn - 200:btn + 400]
    assert 'aria-expanded="false"' in study[btn - 200:btn + 400]
    # Không A: không nút dấu ? mở giải thích
    assert 'aria-label="Cách xếp lịch ôn"' not in study
    assert "help-btn" not in study
    assert "body.study-minimal #reviewScheduleBtn { display: none; }" in study
    # Không Home
    if HOME.exists():
        assert "reviewSchedule" not in HOME.read_text(encoding="utf-8")
    # Modal + nội dung gọn đúng mock, không thuật ngữ FSRS/thuật toán
    modal = study.index('id="reviewScheduleModal"')
    chunk = study[modal:modal + 4000]
    assert 'role="dialog"' in chunk and 'aria-modal="true"' in chunk
    assert 'aria-labelledby="reviewScheduleTitle"' in chunk
    assert 'aria-describedby="reviewScheduleLead"' in chunk
    for text in MODAL_TEXT:
        assert text in chunk, f"thiếu nội dung modal: {text}"
    assert "FSRS" not in chunk and "thuật toán" not in chunk.lower()


def test_modal_focus_escape_backdrop_reduced_motion():
    study = STUDY.read_text(encoding="utf-8")
    for token in (
        "openReviewSchedule", "closeReviewSchedule",
        'reviewScheduleClose', "reviewScheduleOk",
        '"Escape"', "aria-expanded",
        "document.body.style.overflow",
    ):
        assert token in study, f"thiếu hành vi modal: {token}"
    # Tab trap trong modal
    assert "reviewScheduleModal" in study and "Tab" in study
    # reduced-motion tắt animation modal
    css = study[study.index("#reviewScheduleModal") - 200:study.index("#reviewScheduleModal") + 3000]
    assert "prefers-reduced-motion" in study
    assert "animation: none" in study or "animation:none" in study


def test_backdrop_covers_full_viewport_no_space_y_margin():
    """Backdrop phủ kín viewport (Chủ tịch báo 02:44 15/12 layer mờ lệch).

    Modal là con của <main class="space-y-4 md:space-y-5"> nên bị
    space-y cộng margin-top 16/20px, backdrop fixed inset 0 tụt xuống,
    hở dải trên/header và vệt lệch cạnh sidebar. Khóa margin: 0 +
    fixed inset 0 + z-index trên sidebar (30)/tabbar (50)/bong bóng
    chatbot (85) ở cả source lẫn generated; QA đo bounding box
    backdrop = viewport ở 390/768/1440.
    """
    study = STUDY.read_text(encoding="utf-8")
    rule = study[study.index("#reviewScheduleModal {"):]
    rule = rule[:rule.index("}")]
    assert "position: fixed" in rule and "inset: 0" in rule, rule
    assert "margin: 0" in rule, f"backdrop thiếu margin: 0 chống space-y: {rule}"
    assert "z-index: 95" in rule, rule
    for rel in ("frontend/index.html", "frontend/content-only/study.html"):
        gen = (ROOT / rel).read_text(encoding="utf-8")
        grule = gen[gen.index("#reviewScheduleModal {"):]
        grule = grule[:grule.index("}")]
        assert "margin: 0" in grule, f"{rel} backdrop thiếu margin: 0: {grule}"


def test_generated_and_ci_wiring():
    for rel in ("frontend/index.html", "frontend/content-only/study.html"):
        gen = (ROOT / rel).read_text(encoding="utf-8")
        assert 'id="reviewScheduleBtn"' in gen, f"{rel} thiếu dòng B"
        assert 'id="reviewScheduleModal"' in gen, f"{rel} thiếu modal"
    assert "test_review_schedule_explainer_b_regression.py" in CI.read_text(encoding="utf-8")
