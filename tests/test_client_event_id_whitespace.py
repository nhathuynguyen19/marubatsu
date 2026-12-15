"""client_event_id thừa khoảng trắng phải là cùng một khóa dedupe.

Đúng trình tự lỗi: client chấm Thuộc kèm client_event_id
" evt-1 " (khoảng trắng hai đầu), response mất, gửi lại
"evt-1" — trước đây hai khóa dedupe khác nhau nên transition
tiến độ + điểm áp lần hai. Ngược lại id toàn khoảng trắng
truthy nên mọi lần chấm dùng chung một khóa, lần chấm khác
bị coi là retry. Nay chuẩn hóa strip hai đầu, trống -> None
(như không gửi id); khoảng trắng bên trong giữ nguyên.
"""

from __future__ import annotations

from app.services.ranking import clean_client_event_id
from tests.test_grade_retry_idempotent import StubRecorder, _grade
from tests.world import seed_basic, utc


def test_clean_client_event_id():
    assert clean_client_event_id("  evt-1  ") == "evt-1"
    assert clean_client_event_id(" \t\n ") is None
    assert clean_client_event_id("") is None
    assert clean_client_event_id(None) is None
    assert clean_client_event_id("evt-1") == "evt-1"
    # Khoảng trắng bên trong là một phần của id, giữ nguyên.
    assert clean_client_event_id(" a b ") == "a b"


def test_retry_padded_client_event_id_keeps_progress():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    first = _grade(w, w.w_akarui, "  evt-1  ", utc(2026, 12, 14))
    assert (first.mastery_level, first.reps) == ("known", 1)

    retry = _grade(w, w.w_akarui, "evt-1", utc(2026, 12, 16))
    assert retry.reps == 1
    assert retry.last_marked_at == utc(2026, 12, 14)
    assert w.grading._ranking.calls == 1


def test_blank_client_event_id_grades_again():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "   ", utc(2026, 12, 14))
    # stability=3 -> đến hạn 17/12 (Thuộc lặp trước hạn không cộng).
    row = _grade(w, w.w_akarui, " \t ", utc(2026, 12, 17))
    assert row.reps == 2
    assert row.last_marked_at == utc(2026, 12, 17)
