"""Spam lap cung muc truoc han: luat moi 16/12/2026 chan toan phan."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from app.services.errors import ConflictError
from app.services.sync import ProgressPushItem
from tests.test_known_repeat_before_due import StubRecorder
from tests.world import USER1, run, seed_basic, utc

ROOT = Path(__file__).resolve().parent.parent
T0 = utc(2026, 12, 15) + timedelta(hours=15, minutes=9)


def _grade(w, word, event_id, now, grade, stability, difficulty=5.0):
    return run(w.grading.grade_word(
        user_id=USER1, word_id=word.id, grade=grade,
        difficulty=difficulty, stability=stability, now=now,
        client_event_id=event_id, source="lookup_mini_modal"))


def test_forgotten_spam_before_due_keeps_fsrs():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "q0", T0, "good", 3.173)
    for i in range(1, 6):
        with pytest.raises(ConflictError):
            _grade(w, w.w_akarui, f"q{i}", T0 + timedelta(hours=i),
                   "again", 0.5, difficulty=6.0)
    assert w.grading._ranking.calls == 1
    assert len(run(w.grading.list_grade_history(
        USER1, word_id=w.w_akarui.id))) == 1


def test_unknown_and_half_spam_before_due_keeps_fsrs():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "u0", T0, "again", 0.40255, difficulty=7.19)
    for i, grade in enumerate(["again", "hard", "good"], 1):
        with pytest.raises(ConflictError):
            _grade(w, w.w_akarui, f"u{i}", T0 + timedelta(minutes=i),
                   grade, 1.18385, difficulty=6.0)
    row = run(w.grading.get_progress(USER1, w.w_akarui.id))
    assert (row.mastery_level, row.reps) == ("unknown", 0)


def test_due_repeat_same_grade_still_applies():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "d0", T0, "good", 3.173)
    due = T0 + timedelta(days=3)
    row = _grade(w, w.w_akarui, "d1", due + timedelta(days=2),
                 "again", 0.5, difficulty=6.0)
    assert row.mastery_level == "forgotten"
    assert row.last_marked_at == due  # anchor due_at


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
        graded_at=T0 + timedelta(minutes=5))
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    row = [p for p in out.progress if p.word_id == w.w_akarui.id][0]
    assert float(row.stability) == 0.5
    assert row.last_marked_at == T0


def test_client_guard_covers_all_repeat_grades_and_modal_lock():
    js = (ROOT / "frontend/assets/fsrs-grade.js").read_text()
    assert "isBeforeDue" in js and "rollbackCache" in js
