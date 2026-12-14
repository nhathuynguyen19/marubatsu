"""Khóa quy tắc xếp hạng + phi chức năng PTTKHTTT/UML khớp code thật.

Nháp regression sinh bằng OpenRouter ``meta/muse-ember-1.1:free`` rồi
kiểm/chỉnh tay: hằng số điểm đọc thẳng từ ``app/services/ranking.py``
để tài liệu trôi số là test đỏ.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "pttkhttt-uml" / "06-quy-tac-nghiep-vu-kien-truc.md"
RANKING = ROOT / "app" / "services" / "ranking.py"


def _constant(source: str, name: str) -> int:
    match = re.search(rf"^{name} = (\d+)", source, re.MULTILINE)
    assert match, f"không thấy hằng số {name} trong ranking.py"
    return int(match.group(1))


def test_pttkhttt_ranking_points_match_code() -> None:
    document = DOC.read_text(encoding="utf-8")
    source = RANKING.read_text(encoding="utf-8")

    # Khoảng cách ôn lại và các mốc điểm phải khớp hằng số thật.
    gap = re.search(r"REVIEW_GAP = timedelta\(hours=(\d+)\)", source)
    assert gap and f"≥{gap.group(1)} giờ" in document
    for name in ("DAILY_GOAL_POINTS", "COMEBACK_POINTS"):
        assert f"+{_constant(source, name)}" in document, name
    assert f"mục tiêu ngày {_constant(source, 'DAILY_GOAL_WORDS')} từ" in document
    assert f"nghỉ ≥{_constant(source, 'COMEBACK_GAP_DAYS')} ngày" in document
    assert f"≥{_constant(source, 'COMEBACK_MIN_WORDS')} từ" in document
    assert f"nhóm khoảng {_constant(source, 'LEAGUE_GROUP_SIZE')} người" in document
    move = _constant(source, "LEAGUE_MOVE")
    assert f"tốp {move} lên hạng / cuối {move} xuống hạng" in document

    # Điểm chấm từng từ ghi trong docstring luật của ranking.py.
    for marker in ("+10", "+6", "+4", "+3", "+1", "+15", "+10/+20/+30", "+50"):
        assert marker in document, f"thiếu mốc điểm {marker} trong tài liệu"


def test_pttkhttt_nonfunctional_markers() -> None:
    document = DOC.read_text(encoding="utf-8")
    for marker in (
        "khiếm thị",
        "focus/Tab",
        "trình đọc màn hình",
        "aria-live",
        "tương phản",
        "bàn phím",
        "iOS 15.8",
        "lookbehind",
        "Sao lưu logic qua connector",
    ):
        assert marker in document, f"thiếu dấu mốc phi chức năng {marker}"
    assert "Sao lưu thủ công" not in document
