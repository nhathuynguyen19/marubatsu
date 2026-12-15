"""BUG 22:09 15/12/2026: spam nút chấm trước hạn sai độ khó/độ bền.

Chủ tịch báo: bấm Quên rồi chưa đến hạn ôn bấm Quên nữa thì
difficulty/stability bị cộng dồn sai; spam từng từ trong Tra cứu
phải chặn frontend/backend/API.

Quy tắc đích (ma trận lặp cùng mức trước hạn):
- known + Thuộc, forgotten/unknown + Quên/Chưa thuộc,
  half + 50-50, khi chưa tới hạn FSRS: KHÔNG đổi reps/difficulty/
  stability/last_marked_at, không ranking; lịch sử vẫn ghi
  before == after.
- Đổi mức thật (known->Quên lần đầu, forgotten->Thuộc học lại,
  unknown->50-50/Thuộc, half->Thuộc/Chưa thuộc) vẫn áp.
- Đến hạn chấm lại cùng mức vẫn áp như ôn thật.
- Sync bản spam phình không ghi đè server; client applyToCache
  giữ lịch (scheduleUnchanged) cho mọi mức lặp.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from app.services.sync import ProgressPushItem
from tests.test_known_repeat_before_due import StubRecorder
from tests.world import USER1, run, seed_basic, utc

ROOT = Path(__file__).resolve().parent.parent
T0 = utc(2026, 12, 15) + timedelta(hours=15, minutes=9)


def _grade(w, word, event_id, now, grade, stability, difficulty=5.0,
           source="lookup_mini_modal"):
    return run(w.grading.grade_word(
        user_id=USER1, word_id=word.id, grade=grade,
        difficulty=difficulty, stability=stability, now=now,
        client_event_id=event_id, source=source,
    ))


def test_forgotten_spam_before_due_keeps_fsrs():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "q0", T0, "good", 3.173)
    first = _grade(w, w.w_akarui, "q1", T0 + timedelta(hours=1),
                   "again", 0.5, difficulty=6.0)
    assert (first.mastery_level, first.reps) == ("forgotten", 0)
    # Spam Quên 5 lần trước hạn (interval round(0.5)=1 ngày),
    # client gửi difficulty tăng dần/stability tụt dần.
    for i in range(2, 7):
        row = _grade(w, w.w_akarui, f"q{i}",
                     T0 + timedelta(hours=1, minutes=i),
                     "again", 0.5 / i, difficulty=6.0 + i * 0.5)
        assert row.mastery_level == "forgotten"
        assert row.reps == 0
        assert float(row.stability) == 0.5, f"spam Quên {i} đổi stability"
        assert float(row.difficulty) == 6.0, f"spam Quên {i} đổi difficulty"
        assert row.last_marked_at == T0 + timedelta(hours=1)
    # Ranking: Thuộc đầu + Quên đầu, spam không cộng.
    assert w.grading._ranking.calls == 2
    history = run(w.grading.list_grade_history(USER1, word_id=w.w_akarui.id))
    assert len(history) == 7
    spam = [h for h in history if h.client_event_id not in ("q0", "q1")]
    assert all(float(h.stability_after) == 0.5 for h in spam)
    assert all(float(h.difficulty_after) == 6.0 for h in spam)


def test_unknown_and_half_spam_before_due_keeps_fsrs():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    first = _grade(w, w.w_akarui, "u0", T0, "again", 0.40255,
                   difficulty=7.19)
    assert (first.mastery_level, first.reps) == ("unknown", 0)
    for i in range(1, 4):
        row = _grade(w, w.w_akarui, f"u{i}", T0 + timedelta(minutes=i),
                     "again", 0.1, difficulty=9.0)
        assert float(row.stability) == 0.40255
        assert float(row.difficulty) == 7.19
        assert row.last_marked_at == T0
    # Đổi mức thật unknown -> half vẫn áp.
    half = _grade(w, w.w_akarui, "h0", T0 + timedelta(hours=1),
                  "hard", 1.18385, difficulty=6.0)
    assert (half.mastery_level, half.reps) == ("half", 1)
    # Spam 50-50 trước hạn (interval 1 ngày) không cộng reps/FSRS.
    for i in range(1, 4):
        row = _grade(w, w.w_akarui, f"h{i}",
                     T0 + timedelta(hours=1, minutes=i),
                     "hard", 5.0, difficulty=4.0)
        assert (row.mastery_level, row.reps) == ("half", 1)
        # V2: hard same-day từ S0.40255 giữ S (client gửi 1.18385 bị kẹp).
        assert float(row.stability) == 0.40255
        assert abs(float(row.difficulty) - 7.63) < 0.05
        assert row.last_marked_at == T0 + timedelta(hours=1)
    # Học lại half -> Thuộc vẫn áp.
    good = _grade(w, w.w_akarui, "g0", T0 + timedelta(hours=2),
                  "good", 3.173)
    assert (good.mastery_level, good.reps) == ("known", 2)


def test_due_repeat_same_grade_still_applies():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "d0", T0, "good", 3.173)
    _grade(w, w.w_akarui, "d1", T0 + timedelta(hours=1), "again", 0.5,
           difficulty=6.0)
    due = T0 + timedelta(hours=1, days=1)  # interval round(0.5)=1
    row = _grade(w, w.w_akarui, "d2", due, "again", 0.4, difficulty=6.5)
    assert row.mastery_level == "forgotten"
    assert float(row.stability) == 0.4
    assert float(row.difficulty) == 6.5
    assert row.last_marked_at == due


def test_sync_forgotten_spam_inflated_not_taken():
    w = seed_basic()
    w.progress_row(USER1, word=w.w_akarui, mastery_level="forgotten",
                   last_marked_at=T0, reps=0, difficulty=6.0,
                   stability=0.5, ever_known=True)
    item = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="forgotten",
        last_marked_at=T0 + timedelta(minutes=5), reps=0,
        difficulty=9.5, stability=0.05, ever_known=True,
        grade="again", client_event_id="sync-spam-q1",
        graded_at=T0 + timedelta(minutes=5),
    )
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    row = [p for p in out.progress if p.word_id == w.w_akarui.id][0]
    assert float(row.stability) == 0.5
    assert float(row.difficulty) == 6.0
    assert row.last_marked_at == T0


def test_client_guard_covers_all_repeat_grades_and_modal_lock():
    js = (ROOT / "frontend/assets/fsrs-grade.js").read_text()
    assert "isRepeatBeforeDue" in js
    assert "scheduleUnchanged" in js
    lookup = (ROOT / "frontend/src/content/lookup/index.html").read_text()
    # Modal khóa nút vừa chấm để spam cùng nút không sinh sự kiện mới.
    assert "miniGradeLock" in lookup
