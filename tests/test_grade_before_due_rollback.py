"""Nut cham hien du chan toi han FSRS + rollback lan moi nhat.

Chu tich duyet mock 09:56 16/12/2026. Truoc han moi duong cham
(API/sync/client) bi chan, khong doi progress/history/ranking.
Cham den han anchor tai due_at (khong luc bam muon); rollback chi
lan moi nhat: chua cham ve chua cham, den han ve trang thai truoc
da qua han bam lai ngay.
"""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from app.services.errors import ConflictError
from app.services.sync import ProgressPushItem, RollbackPushItem
from tests.test_known_repeat_before_due import StubRecorder
from tests.world import USER1, run, seed_basic, utc

ROOT = Path(__file__).resolve().parent.parent
T0 = utc(2026, 12, 16)


def _grade(w, word, event, now, grade, stability, difficulty=5.0):
    return run(w.grading.grade_word(
        user_id=USER1, word_id=word.id, grade=grade,
        difficulty=difficulty, stability=stability, now=now,
        client_event_id=event, source="lookup_mini_modal"))


def _rollback(w, word, expected, event, now):
    return run(w.grading.rollback_grade(
        user_id=USER1, word_id=word.id,
        expected_client_event_id=expected,
        rollback_event_id=event, now=now))


def test_every_grade_before_due_blocked_no_side_effects():
    for first_grade, mastery in [
            ("again", "unknown"), ("hard", "half"), ("good", "known")]:
        for grade in ("again", "hard", "good"):
            w = seed_basic()
            w.grading._ranking = StubRecorder()
            row = _grade(w, w.w_akarui, "e0", T0, first_grade, 3.173)
            assert row.mastery_level == mastery
            before = (row.mastery_level, row.reps, float(row.difficulty),
                      float(row.stability), row.last_marked_at,
                      row.updated_at, row.ever_known)
            with pytest.raises(ConflictError) as exc:
                _grade(w, w.w_akarui, "e1", T0 + timedelta(hours=12),
                       grade, 9.0, difficulty=9.0)
            assert getattr(exc.value, "reason", None) == "grade_before_due"
            assert exc.value.due_at > T0 + timedelta(hours=12)
            row2 = run(w.grading.get_progress(USER1, w.w_akarui.id))
            after = (row2.mastery_level, row2.reps, float(row2.difficulty),
                     float(row2.stability), row2.last_marked_at,
                     row2.updated_at, row2.ever_known)
            assert after == before
            hist = run(w.grading.list_grade_history(
                USER1, word_id=w.w_akarui.id))
            assert len(hist) == 1
            assert w.grading._ranking.calls == 1


def test_due_boundary_and_anchor_late_grade():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "a0", T0, "good", 7.0)  # due T0+7
    with pytest.raises(ConflictError):
        _grade(w, w.w_akarui, "a1", T0 + timedelta(days=7, seconds=-1),
               "again", 0.5, difficulty=6.0)
    # Bam muon ngay 10: anchor ngay 7, han tiep tinh tu ngay 7.
    row = _grade(w, w.w_akarui, "a2", T0 + timedelta(days=10),
                 "again", 0.5, difficulty=6.0)
    assert row.mastery_level == "forgotten"
    assert row.last_marked_at == T0 + timedelta(days=7)
    hist = run(w.grading.list_grade_history(USER1, word_id=w.w_akarui.id))
    assert hist[0].graded_at == T0 + timedelta(days=10)
    assert hist[0].anchor_at == T0 + timedelta(days=7)
    assert hist[0].last_marked_before == T0
    assert hist[0].ever_known_before is True


def test_rollback_first_grade_back_to_ungraded():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "r0", T0, "good", 3.173)
    out = _rollback(w, w.w_akarui, "r0", "rb0", T0 + timedelta(hours=1))
    assert out is None
    assert run(w.grading.get_progress(USER1, w.w_akarui.id)) is None
    assert run(w.grading.list_grade_history(
        USER1, word_id=w.w_akarui.id)) == []
    # Rollback nua / retry cung event: idempotent, khong loi, khong lui.
    assert _rollback(w, w.w_akarui, "r0", "rb0",
                     T0 + timedelta(hours=2)) is None
    # Cham lai duoc ngay 3 nut.
    row = _grade(w, w.w_akarui, "r1", T0 + timedelta(hours=2),
                 "hard", 1.18385, difficulty=6.0)
    assert (row.mastery_level, row.reps) == ("half", 1)


def test_rollback_due_grade_restores_overdue_state_regrade_same_anchor():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "d0", T0, "good", 7.0)
    _grade(w, w.w_akarui, "d1", T0 + timedelta(days=10),
           "again", 0.5, difficulty=6.0)
    out = _rollback(w, w.w_akarui, "d1", "rb1", T0 + timedelta(days=11))
    assert out.mastery_level == "known"
    assert out.last_marked_at == T0
    assert out.ever_known is True
    # Rollback lan hai truoc khi cham lai: xung dot, khong ve chua cham.
    with pytest.raises(ConflictError) as exc:
        _rollback(w, w.w_akarui, "d0", "rb2", T0 + timedelta(days=11))
    assert exc.value.reason == "grade_rollback_conflict"
    # Bam lai ngay, anchor van due cu T0+7.
    row = _grade(w, w.w_akarui, "d2", T0 + timedelta(days=11),
                 "good", 15.0)
    assert row.last_marked_at == T0 + timedelta(days=7)


def test_rollback_stale_expected_conflict_no_change():
    w = seed_basic()
    _grade(w, w.w_akarui, "s0", T0, "good", 3.173)
    with pytest.raises(ConflictError):
        _rollback(w, w.w_akarui, "other-device", "rbx",
                  T0 + timedelta(hours=1))
    row = run(w.grading.get_progress(USER1, w.w_akarui.id))
    assert row.mastery_level == "known"
    assert len(run(w.grading.list_grade_history(
        USER1, word_id=w.w_akarui.id))) == 1


def test_sync_before_due_item_rejected_others_apply_no_history():
    w = seed_basic()
    w.progress_row(USER1, word=w.w_akarui, mastery_level="known",
                   last_marked_at=T0, reps=1, difficulty=5.0,
                   stability=7.0, ever_known=True)
    bad = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="forgotten",
        last_marked_at=T0 + timedelta(days=1), reps=0,
        difficulty=6.0, stability=0.5, ever_known=True,
        grade="again", client_event_id="sync-bad",
        graded_at=T0 + timedelta(days=1))
    good = ProgressPushItem(
        word_id=w.w_takai.id, mastery_level="known",
        last_marked_at=T0 + timedelta(days=1), reps=1,
        difficulty=5.0, stability=3.173, ever_known=True,
        grade="good", client_event_id="sync-good",
        graded_at=T0 + timedelta(days=1))
    out = run(w.sync.push(user_id=USER1, progress=[bad, good], states=[]))
    rows = {p.word_id: p for p in out.progress}
    assert rows[w.w_akarui.id].mastery_level == "known"
    assert rows[w.w_akarui.id].last_marked_at == T0
    assert rows[w.w_takai.id].mastery_level == "known"
    assert run(w.grading.list_grade_history(
        USER1, word_id=w.w_akarui.id)) == []


def test_sync_rollback_item_and_snapshot_not_resurrect():
    w = seed_basic()
    _grade(w, w.w_akarui, "g0", T0, "good", 3.173)
    out = run(w.sync.push(
        user_id=USER1, progress=[], states=[],
        rollbacks=[RollbackPushItem(
            word_id=w.w_akarui.id, expected_client_event_id="g0",
            rollback_event_id="rb-sync")]))
    assert [p for p in out.progress
            if p.word_id == w.w_akarui.id] == []
    # Snapshot cu gui lai khong hoi sinh lan cham da void.
    stale = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="known",
        last_marked_at=T0, reps=1, difficulty=5.0, stability=3.173,
        ever_known=True, grade="good", client_event_id="g0",
        graded_at=T0)
    out2 = run(w.sync.push(user_id=USER1, progress=[stale], states=[]))
    assert [p for p in out2.progress
            if p.word_id == w.w_akarui.id] == []


def test_client_blocked_and_rollback_contract():
    # UI modal/Trang hoc do Thiet ke phu trach; Backend khoa
    # contract dung chung offline trong fsrs-grade.js.
    js = (ROOT / "frontend/assets/fsrs-grade.js").read_text()
    assert "isBeforeDue" in js and "rollbackCache" in js
    assert "rollback_before" in js and "anchor_at" in js


def test_rollback_subtracts_ranking_points_once():
    w = seed_basic()

    class Rec(StubRecorder):
        def __init__(self):
            super().__init__()
            self.rollbacks = []

        async def record_rollback(self, **kw):
            self.rollbacks.append(kw)
            return -kw["points"]

    w.grading._ranking = Rec()
    _grade(w, w.w_akarui, "rp0", T0, "good", 3.173)
    hist = run(w.grading.list_grade_history(
        USER1, word_id=w.w_akarui.id))
    assert hist[0].ranking_points == 10
    _rollback(w, w.w_akarui, "rp0", "rb-rp", T0 + timedelta(hours=1))
    assert len(w.grading._ranking.rollbacks) == 1
    assert w.grading._ranking.rollbacks[0]["points"] == 10
    assert w.grading._ranking.rollbacks[0]["graded_at"] == T0
    # Retry cung rollback event: khong tru lan hai.
    _rollback(w, w.w_akarui, "rp0", "rb-rp", T0 + timedelta(hours=2))
    assert len(w.grading._ranking.rollbacks) == 1


def test_custom_word_before_due_and_rollback():
    w = seed_basic()
    custom = run(w.words_svc.create_custom_word(
        user_id=USER1, lesson_id=w.lesson_a1_l1.id,
        written_form="ねこ", reading="ねこ", meaning="mèo")).custom_word
    row = run(w.grading.grade_custom_word(
        user_id=USER1, custom_word_id=custom.id, grade="good",
        difficulty=5.0, stability=3.173, now=T0,
        client_event_id="cu0"))
    assert row.mastery_level == "known"
    with pytest.raises(ConflictError):
        run(w.grading.grade_custom_word(
            user_id=USER1, custom_word_id=custom.id, grade="again",
            difficulty=6.0, stability=0.5,
            now=T0 + timedelta(hours=1), client_event_id="cu1"))
    out = run(w.grading.rollback_grade(
        user_id=USER1, custom_word_id=custom.id,
        expected_client_event_id="cu0", rollback_event_id="rb-cu",
        now=T0 + timedelta(hours=2)))
    assert out is None
