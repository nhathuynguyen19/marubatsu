"""Chấm từ Kho gửi lại cùng client_event_id phải idempotent.

Đúng trình tự lỗi: client chấm Thuộc kèm client_event_id, server
ghi progress + ranking event nhưng response mất (timeout/offline),
client gửi lại đúng payload. Trước đây điểm được dedupe nhưng
transition tiến độ vẫn áp lần hai: reps tăng, last_marked_at dời
(đẩy ngày đến hạn FSRS). Nay retry trả progress nguyên trạng.
"""

from __future__ import annotations

from tests.world import USER1, run, seed_basic, utc


class StubRecorder:
    """Recorder tối thiểu: dedupe điểm theo client_event_id như thật."""

    def __init__(self) -> None:
        self.events: set[str] = set()
        self.calls = 0

    async def has_grade_event(self, user_id, client_event_id) -> bool:
        return f"{user_id}:{client_event_id}" in self.events

    async def record_grade(self, **kw) -> int:
        self.calls += 1
        key = f"{kw['user_id']}:{kw.get('client_event_id')}"
        if kw.get("client_event_id") and key in self.events:
            return 0
        if kw.get("client_event_id"):
            self.events.add(key)
        return 10


def _grade(w, word, event_id, now, grade="good"):
    return run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=word.id,
            grade=grade,
            difficulty=5.0,
            stability=3.0,
            now=now,
            client_event_id=event_id,
        )
    )


def test_retry_same_client_event_id_keeps_progress():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    first = _grade(w, w.w_akarui, "evt-retry-1", utc(2026, 12, 14))
    assert (first.mastery_level, first.reps) == ("known", 1)
    commits = w.session.commits

    # Gửi lại đúng event sau 2 ngày (response lần đầu bị mất).
    retry = _grade(w, w.w_akarui, "evt-retry-1", utc(2026, 12, 16))
    assert retry.mastery_level == "known"
    assert retry.reps == 1
    assert retry.last_marked_at == utc(2026, 12, 14)
    assert w.session.commits == commits
    assert w.grading._ranking.calls == 1


def test_new_client_event_id_grades_again():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "evt-a", utc(2026, 12, 14))
    # stability=3 -> đến hạn 17/12; Thuộc lặp trước hạn không cộng
    # (BUG 'mikka'), event mới đúng hạn mới là ôn thật.
    row = _grade(w, w.w_akarui, "evt-b", utc(2026, 12, 17))
    assert row.reps == 2
    assert row.last_marked_at == utc(2026, 12, 17)
    assert w.grading._ranking.calls == 2


def test_no_client_event_id_keeps_old_behavior():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, None, utc(2026, 12, 14))
    row = _grade(w, w.w_akarui, None, utc(2026, 12, 17))
    assert row.reps == 2
    assert row.last_marked_at == utc(2026, 12, 17)
