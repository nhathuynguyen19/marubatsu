"""Luan phien truoc han: luat moi 16/12/2026 chan MOI muc.

Thay khoa phien 15 phut cu: co tien do chua toi han thi doi muc
lan dau/luan phien deu 409, khong history/ranking; sua nham bang
rollback. Den han cham lai ap, anchor due_at.
"""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from app.services.errors import ConflictError
from app.services.sync import ProgressPushItem
from tests.test_known_repeat_before_due import StubRecorder
from tests.world import USER1, run, seed_basic, utc

ROOT = Path(__file__).resolve().parent.parent
T0 = utc(2026, 12, 15) + timedelta(hours=15, minutes=33)


def _grade(w, word, event_id, now, grade, stability, difficulty=5.0):
    return run(w.grading.grade_word(
        user_id=USER1, word_id=word.id, grade=grade,
        difficulty=difficulty, stability=stability, now=now,
        client_event_id=event_id, source="lookup_mini_modal"))


def test_alternating_known_forgotten_spam_locked():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "a0", T0, "good", 3.17, difficulty=5.28)
    for i, grade in enumerate(["again", "good", "again", "good"], 1):
        with pytest.raises(ConflictError):
            _grade(w, w.w_akarui, f"a{i}", T0 + timedelta(minutes=i),
                   grade, 0.5, difficulty=6.0)
    row = run(w.grading.get_progress(USER1, w.w_akarui.id))
    assert (row.mastery_level, row.reps) == ("known", 1)
    assert row.last_marked_at == T0
    assert w.grading._ranking.calls == 1
    assert len(run(w.grading.list_grade_history(
        USER1, word_id=w.w_akarui.id))) == 1


def test_alternating_unknown_half_spam_locked():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "u0", T0, "again", 0.40255, difficulty=7.19)
    for i, grade in enumerate(["hard", "again", "good"], 1):
        with pytest.raises(ConflictError):
            _grade(w, w.w_akarui, f"u{i}", T0 + timedelta(minutes=i),
                   grade, 1.18385, difficulty=6.5)
    assert w.grading._ranking.calls == 1


def test_progression_and_window_expiry_and_due_still_apply():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "p0", T0, "again", 0.40255, difficulty=7.19)
    # Het cua so 15 phut van truoc han (interval 1 ngay): van chan.
    with pytest.raises(ConflictError):
        _grade(w, w.w_akarui, "p1", T0 + timedelta(minutes=40),
               "good", 3.173)
    due = T0 + timedelta(days=1)
    row = _grade(w, w.w_akarui, "p2", due, "good", 3.173)
    assert row.mastery_level == "known"
    assert row.last_marked_at == due


def test_study_relearn_chain_not_locked_then_flip_locked():
    w = seed_basic()
    _grade(w, w.w_akarui, "r0", T0, "good", 3.173)
    with pytest.raises(ConflictError):
        _grade(w, w.w_akarui, "r1", T0 + timedelta(minutes=1),
               "again", 0.5, difficulty=6.5)


def test_sync_alternating_spam_not_taken():
    w = seed_basic()
    _grade(w, w.w_akarui, "s0", T0, "good", 3.17, difficulty=5.28)
    item = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="forgotten",
        last_marked_at=T0 + timedelta(minutes=3), reps=0,
        difficulty=9.5, stability=0.05, ever_known=True,
        grade="again", client_event_id="sync-alt-q1",
        graded_at=T0 + timedelta(minutes=3))
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    row = [p for p in out.progress if p.word_id == w.w_akarui.id][0]
    assert row.mastery_level == "known"
    assert row.last_marked_at == T0


def test_client_guard_alternating_and_modal_lock():
    js = (ROOT / "frontend/assets/fsrs-grade.js").read_text()
    assert "isBeforeDue" in js and "rollbackCache" in js
