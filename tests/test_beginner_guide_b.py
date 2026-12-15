"""Hướng dẫn nhập môn 6 bước vị trí B (duyệt 15/12/2026).

Exact-sequence khóa ở QA Playwright; test này khóa source + generated:
ba điểm vào, nhớ đã xem/bỏ qua trên máy, không ép người có tiến độ,
dialog a11y, không hứa tính năng bấm từng từ kana.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOME = (ROOT / "frontend/src/content/home/index.html").read_text(encoding="utf-8")
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
GUIDE = (ROOT / "frontend/assets/beginner-guide.js").read_text(encoding="utf-8")


def test_three_entry_points_position_b():
    assert 'id="beginnerHomeOpen" data-beginner-guide-open' in HOME
    assert "Mới học tiếng Nhật? Xem hướng dẫn 1 phút" in HOME
    assert 'id="beginnerFirstCard"' in STUDY and "hidden" in STUDY.split('id="beginnerFirstCard"')[1][:120]
    assert "Lần đầu học tiếng Nhật?" in STUDY
    assert 'id="beginnerFirstSkip"' in STUDY
    assert 'id="beginnerReplay" data-beginner-guide-open' in STUDY
    assert "Xem lại hướng dẫn nhập môn" in STUDY
    assert HOME.count("assets/beginner-guide.js") == 1
    assert STUDY.count("assets/beginner-guide.js") == 1


def test_six_steps_content_no_kana_tap_promise():
    for title in ("Ba loại chữ", "Chữ gạch vàng bấm được", "Lật thẻ để xem đáp án",
                  "Chấm mức nhớ của bạn", "“Đến hạn” là gì?", "Luyện viết từng chữ"):
        assert title in GUIDE
    assert "学校" in GUIDE and "がっこう" in GUIDE and "ガッコウ" in GUIDE
    assert "FSRS" not in GUIDE


def test_kanji_step_exact_approved_text():
    """Chủ tịch duyệt nguyên văn 13:08 15/12/2026; bỏ thẻ HTML vẫn đúng chữ."""
    segment = GUIDE.split('title: "Chữ gạch vàng bấm được"', 1)[1].split(
        'title: "Lật thẻ để xem đáp án"', 1)[0]
    visible = re.sub(r"<[^>]+>", "", segment.replace('\\"', '"'))
    assert (
        "学校 gồm 学 “học” và 校 “trường”. Mỗi chữ kanji có nghĩa riêng, "
        "nên bạn bấm từng chữ để xem nghĩa, cách đọc và thứ tự nét."
    ) in visible
    assert (
        "がっこう chỉ ghi lại âm đọc. Từng chữ kana không có nghĩa riêng "
        "nên không bấm riêng; muốn xem nghĩa cả từ, bạn lật thẻ."
    ) in visible
    assert "Vì sao kanji bấm được?" not in GUIDE
    assert "hiện chưa bấm riêng từng chữ kana" not in GUIDE


def test_seen_skip_remembered_and_progress_not_forced():
    assert 'var KEY = "marubatsu-beginner-guide-v1"' in GUIDE
    assert "card.hidden = seen() || hasProgress()" in GUIDE
    assert "home.hidden = hasProgress()" in GUIDE
    assert "marubatsu-grade-cache-v1" in GUIDE
    # Không tự bật sheet khi tải trang: openGuide chỉ gọi từ click/API.
    assert GUIDE.count("openGuide(") == 2  # định nghĩa + click handler


def test_dialog_a11y_and_touch_targets():
    assert 'role=\\"dialog\\" aria-modal=\\"true\\"' in GUIDE
    assert 'aria-labelledby=\\"beginnerGuideTitle\\"' in GUIDE
    assert 'role=\\"status\\" aria-live=\\"polite\\"' in GUIDE
    for key in ('"Escape"', '"Tab"'):
        assert key in GUIDE
    assert "returnFocus.focus()" in GUIDE
    assert "min-height:44px" in GUIDE
    assert "prefers-reduced-motion: reduce" in GUIDE
    assert "safe-area-inset-bottom" in GUIDE


def test_generated_pages_carry_guide():
    for path in ("frontend/home.html", "frontend/content-only/home.html"):
        gen = (ROOT / path).read_text(encoding="utf-8")
        assert "beginnerHomeOpen" in gen and "beginner-guide" in gen, path
    for path in ("frontend/index.html", "frontend/content-only/study.html"):
        gen = (ROOT / path).read_text(encoding="utf-8")
        assert "beginnerFirstCard" in gen and "beginnerReplay" in gen, path
