"""BUG 13:21 15/12/2026: chấm Thuộc lại nhiều lần trước hạn kéo dài lịch ôn.

Đúng trình tự Chủ tịch thử ('mikka'): từ mới chấm Thuộc lần đầu,
rồi chấm Thuộc lại nhiều lần cùng buổi. Client cũ nhân stability
~1,408 lần mỗi lần (FSRS same-day) và dời last_marked_at, server
tin số client + reps+1 vô điều kiện, sync nhận bản phình.

Quy tắc đích: Thuộc lặp khi đã known và chưa tới hạn FSRS
(last_marked_at + round(stability) ngày) KHÔNG đổi reps /
difficulty / stability / last_marked_at, không cộng ranking;
lịch sử chấm vẫn ghi đủ từng lần (before == after). Đến hạn
Thuộc thật vẫn cộng như cũ. Chưa thuộc/Quên trước hạn vẫn áp.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from app.services.sync import ProgressPushItem
from tests.world import USER1, run, seed_basic, utc

ROOT = Path(__file__).resolve().parent.parent


class StubRecorder:
    def __init__(self) -> None:
        self.events: set[str] = set()
        self.calls = 0

    async def has_grade_event(self, user_id, client_event_id) -> bool:
        return f"{user_id}:{client_event_id}" in self.events

    async def record_grade(self, **kw) -> int:
        self.calls += 1
        if kw.get("client_event_id"):
            self.events.add(f"{kw['user_id']}:{kw['client_event_id']}")
        return 10


def _grade(w, word, event_id, now, grade="good", stability=3.173,
           difficulty=5.0, source="study_card"):
    return run(w.grading.grade_word(
        user_id=USER1, word_id=word.id, grade=grade,
        difficulty=difficulty, stability=stability, now=now,
        client_event_id=event_id, source=source,
    ))


def test_known_repeat_same_session_does_not_extend_schedule():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    t0 = utc(2026, 12, 15) + timedelta(hours=6, minutes=21)
    first = _grade(w, w.w_akarui, "mikka-0", t0)
    assert (first.mastery_level, first.reps) == ("known", 1)

    # Thuộc lại 5 lần cùng buổi, client gửi stability phình dần.
    s = 3.173
    for i in range(1, 6):
        s *= 1.4078
        row = _grade(w, w.w_akarui, f"mikka-{i}",
                     t0 + timedelta(minutes=i), stability=s,
                     difficulty=4.5)
        assert row.mastery_level == "known"
        assert row.reps == 1, f"lần lặp {i} cộng reps"
        assert float(row.stability) == 3.173, f"lần lặp {i} phình stability"
        assert float(row.difficulty) == 5.0
        assert row.last_marked_at == t0, f"lần lặp {i} dời last_marked_at"

    # Ranking chỉ lần đầu; lịch sử vẫn đủ 6 dòng, before == after ở lặp.
    assert w.grading._ranking.calls == 1
    history = run(w.grading.list_grade_history(USER1, word_id=w.w_akarui.id))
    assert len(history) == 6
    repeats = [h for h in history if h.client_event_id != "mikka-0"]
    assert all(float(h.stability_after) == 3.173 for h in repeats)
    assert all(h.reps_after == 1 for h in repeats)


def test_known_repeat_before_due_next_day_and_modal_source():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    t0 = utc(2026, 12, 15) + timedelta(hours=6, minutes=21)
    _grade(w, w.w_akarui, "evt-0", t0)  # interval round(3.173)=3 ngày
    # +2 ngày: qua mốc ranking 20h nhưng chưa đến hạn -> vẫn không cộng.
    row = _grade(w, w.w_akarui, "evt-1", t0 + timedelta(days=2),
                 stability=9.0, source="lookup_mini_modal")
    assert row.reps == 1
    assert float(row.stability) == 3.173
    assert row.last_marked_at == t0
    assert w.grading._ranking.calls == 1


def test_due_review_good_still_advances():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    t0 = utc(2026, 12, 15) + timedelta(hours=6, minutes=21)
    _grade(w, w.w_akarui, "evt-0", t0)
    due = t0 + timedelta(days=3)
    row = _grade(w, w.w_akarui, "evt-due", due, stability=8.0)
    assert row.reps == 2
    assert float(row.stability) == 8.0
    assert row.last_marked_at == due
    assert w.grading._ranking.calls == 2


def test_forgotten_before_due_still_applies_then_good_counts():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    t0 = utc(2026, 12, 15) + timedelta(hours=6, minutes=21)
    _grade(w, w.w_akarui, "evt-0", t0)
    row = _grade(w, w.w_akarui, "evt-q", t0 + timedelta(hours=1),
                 grade="again", stability=0.5)
    assert (row.mastery_level, row.reps) == ("forgotten", 0)
    row = _grade(w, w.w_akarui, "evt-g", t0 + timedelta(hours=2),
                 stability=1.2)
    assert (row.mastery_level, row.reps) == ("known", 1)
    # V2: D/S client lệch FSRS bị server kẹp (1.2 -> ~2.238).
    assert abs(float(row.stability) - 2.238) < 0.01


def test_sync_inflated_repeat_before_due_is_not_taken():
    w = seed_basic()
    t0 = utc(2026, 12, 15) + timedelta(hours=6, minutes=21)
    w.progress_row(USER1, word=w.w_akarui, mastery_level="known",
                   last_marked_at=t0, reps=1, difficulty=5.0,
                   stability=3.173, ever_known=True)
    # Máy kia chấm Thuộc lặp cùng buổi rồi sync bản phình.
    item = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="known",
        last_marked_at=t0 + timedelta(minutes=5), reps=6,
        difficulty=4.0, stability=17.0, ever_known=True,
        grade="good", client_event_id="sync-mikka-1",
    )
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    row = [p for p in out.progress if p.word_id == w.w_akarui.id][0]
    assert row.reps == 1
    assert float(row.stability) == 3.173
    assert row.last_marked_at == t0


def test_client_apply_to_cache_keeps_fsrs_before_due():
    js = (ROOT / "frontend/assets/fsrs-grade.js").read_text()
    # Guard client: known + chưa due + good -> giữ difficulty/stability/
    # last_marked_at cũ, chỉ ghi graded_at thật cho lịch sử sync.
    assert "scheduleUnchanged" in js
    assert "graded_at" in js
    sync_js = (ROOT / "frontend/assets/sync-modal.js").read_text()
    assert "graded_at" in sync_js
