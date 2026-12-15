"""BUG 22:33-22:34 15/12/2026: spam đổi mức luân phiên trước hạn.

Chủ tịch báo: bấm Thuộc, Quên, Thuộc, Quên... luân phiên từ iie
thì lỗi luôn; bổ sung spam luân phiên Chưa thuộc <-> Thuộc 50-50.
Guard #924 chỉ chặn lặp CÙNG mức; đổi mức luân phiên mỗi lần đều
là transition thật nên D/S/reps/last/ranking cộng dồn sai.

Quy tắc đích (khóa phiên đổi mức trước hạn):
- Trong cửa sổ phiên 15 phút, đã có >= 2 lần đổi mức thật của
  cùng user+từ mà lần chấm mới quay lại mức của lần đổi gần nhất
  (lật qua lật lại) và chưa tới hạn FSRS: khóa — giữ nguyên
  mastery/reps/D/S/last, không ranking, lịch sử before == after.
- Sửa nhầm hợp lệ vẫn qua: lapse đầu (known->Quên), học lại/
  sửa nhầm lần đầu (forgotten->Thuộc), tiến bộ unknown->50-50
  ->Thuộc, half->Thuộc/Chưa thuộc lần đầu.
- Hết cửa sổ phiên hoặc đúng/sau hạn: chấm lại áp như thường.
- Áp API grade trực tiếp, sync/offline, client Học/Viết/modal.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from app.services.sync import ProgressPushItem
from tests.test_known_repeat_before_due import StubRecorder
from tests.world import USER1, run, seed_basic, utc

ROOT = Path(__file__).resolve().parent.parent
T0 = utc(2026, 12, 15) + timedelta(hours=15, minutes=33)


def _grade(w, word, event_id, now, grade, stability, difficulty=5.0,
           source="lookup_mini_modal"):
    return run(w.grading.grade_word(
        user_id=USER1, word_id=word.id, grade=grade,
        difficulty=difficulty, stability=stability, now=now,
        client_event_id=event_id, source=source,
    ))


def test_alternating_known_forgotten_spam_locked():
    """Ca iie: Thuộc -> Quên -> Thuộc -> Quên -> Thuộc... trước hạn."""
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "a0", T0, "good", 3.17, difficulty=5.28)
    # Lapse đầu + học lại/sửa nhầm lần đầu: vẫn áp.
    lapse = _grade(w, w.w_akarui, "a1", T0 + timedelta(minutes=1),
                   "again", 0.5, difficulty=6.0)
    assert (lapse.mastery_level, lapse.reps) == ("forgotten", 0)
    relearn = _grade(w, w.w_akarui, "a2", T0 + timedelta(minutes=2),
                     "good", 0.6, difficulty=5.9)
    assert (relearn.mastery_level, relearn.reps) == ("known", 1)
    # Từ đây luân phiên trong cửa sổ phiên: khóa đứng yên.
    for i, grade in enumerate(["again", "good", "again", "good"], start=3):
        row = _grade(w, w.w_akarui, f"a{i}",
                     T0 + timedelta(minutes=i), grade,
                     0.1 * i, difficulty=9.0)
        assert row.mastery_level == "known", f"luân phiên {grade} đổi mastery"
        assert row.reps == 1
        assert float(row.stability) == 0.6
        assert float(row.difficulty) == 5.9
        assert row.last_marked_at == T0 + timedelta(minutes=2)
    # Ranking chỉ 3 lần áp thật, spam luân phiên không cộng.
    assert w.grading._ranking.calls == 3
    history = run(w.grading.list_grade_history(USER1, word_id=w.w_akarui.id))
    assert len(history) == 7
    locked = [h for h in history
              if h.client_event_id in ("a3", "a4", "a5", "a6")]
    assert all(h.mastery_before == h.mastery_after == "known"
               for h in locked)
    assert all(float(h.stability_after) == 0.6 for h in locked)


def test_alternating_unknown_half_spam_locked():
    """Bổ sung 22:34: Chưa thuộc <-> Thuộc 50-50 luân phiên."""
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    first = _grade(w, w.w_akarui, "u0", T0, "again", 0.40255,
                   difficulty=7.19)
    assert (first.mastery_level, first.reps) == ("unknown", 0)
    half = _grade(w, w.w_akarui, "u1", T0 + timedelta(minutes=1),
                  "hard", 1.18385, difficulty=6.5)
    assert (half.mastery_level, half.reps) == ("half", 1)
    # Sửa nhầm lần đầu half -> Chưa thuộc vẫn áp.
    back = _grade(w, w.w_akarui, "u2", T0 + timedelta(minutes=2),
                  "again", 0.40255, difficulty=7.0)
    assert (back.mastery_level, back.reps) == ("unknown", 0)
    # Luân phiên tiếp trong cửa sổ: khóa ở unknown.
    for i, grade in enumerate(["hard", "again", "hard"], start=3):
        row = _grade(w, w.w_akarui, f"u{i}",
                     T0 + timedelta(minutes=i), grade,
                     5.0, difficulty=3.0)
        assert row.mastery_level == "unknown"
        assert row.reps == 0
        assert float(row.stability) == 0.40255
        assert float(row.difficulty) == 7.0
        assert row.last_marked_at == T0 + timedelta(minutes=2)
    assert w.grading._ranking.calls == 3


def test_progression_and_window_expiry_and_due_still_apply():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    # Tiến bộ unknown -> half -> known trong cửa sổ: không khóa.
    _grade(w, w.w_akarui, "p0", T0, "again", 0.40255, difficulty=7.19)
    _grade(w, w.w_akarui, "p1", T0 + timedelta(minutes=1),
           "hard", 1.18385, difficulty=6.5)
    good = _grade(w, w.w_akarui, "p2", T0 + timedelta(minutes=2),
                  "good", 3.173, difficulty=5.5)
    assert (good.mastery_level, good.reps) == ("known", 2)
    # Lapse sớm sau tiến bộ vẫn áp (không phải lật lại mức cũ).
    lapse = _grade(w, w.w_akarui, "p3", T0 + timedelta(minutes=3),
                   "again", 0.5, difficulty=6.5)
    assert lapse.mastery_level == "forgotten"
    # Hết cửa sổ phiên 15 phút kể từ lần đổi mức thật gần nhất
    # còn trong cửa sổ: học lại áp như thường.
    relearn = _grade(w, w.w_akarui, "p4", T0 + timedelta(minutes=40),
                     "good", 0.6, difficulty=6.4)
    assert (relearn.mastery_level, relearn.reps) == ("known", 1)
    # Đúng hạn (interval round(0.6)=1 ngày) Quên áp như ôn thật.
    due = T0 + timedelta(minutes=40, days=1)
    row = _grade(w, w.w_akarui, "p5", due, "again", 0.4, difficulty=7.0)
    assert row.mastery_level == "forgotten"
    assert float(row.stability) == 0.4
    assert row.last_marked_at == due


def test_study_relearn_chain_not_locked_then_flip_locked():
    """Chuỗi học thật unknown->known->forgotten->known vẫn áp;
    lật Quên tiếp trong cửa sổ mới khóa."""
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, "r0", T0, "again", 0.40255, difficulty=7.19)
    _grade(w, w.w_akarui, "r1", T0 + timedelta(minutes=1),
           "good", 3.173, difficulty=5.5)
    _grade(w, w.w_akarui, "r2", T0 + timedelta(minutes=2),
           "again", 0.5, difficulty=6.5)
    relearn = _grade(w, w.w_akarui, "r3", T0 + timedelta(minutes=3),
                     "good", 0.6, difficulty=6.4)
    assert (relearn.mastery_level, relearn.reps) == ("known", 1)
    locked = _grade(w, w.w_akarui, "r4", T0 + timedelta(minutes=4),
                    "again", 0.1, difficulty=9.0)
    assert locked.mastery_level == "known"
    # V2: D/S client lệch FSRS bị server kẹp (0.6 -> ~0.40).
    assert abs(float(locked.stability) - 0.3997) < 0.01
    assert locked.last_marked_at == T0 + timedelta(minutes=3)


def test_sync_alternating_spam_not_taken():
    """Sync/API trực tiếp luân phiên: bản spam không ghi đè server."""
    w = seed_basic()
    _grade(w, w.w_akarui, "s0", T0, "good", 3.17, difficulty=5.28)
    _grade(w, w.w_akarui, "s1", T0 + timedelta(minutes=1),
           "again", 0.5, difficulty=6.0)
    _grade(w, w.w_akarui, "s2", T0 + timedelta(minutes=2),
           "good", 0.6, difficulty=5.9)
    item = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="forgotten",
        last_marked_at=T0 + timedelta(minutes=3), reps=0,
        difficulty=9.5, stability=0.05, ever_known=True,
        grade="again", client_event_id="sync-alt-q1",
        graded_at=T0 + timedelta(minutes=3),
    )
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    row = [p for p in out.progress if p.word_id == w.w_akarui.id][0]
    assert row.mastery_level == "known"
    assert float(row.stability) == 0.6
    assert float(row.difficulty) == 5.9
    assert row.last_marked_at == T0 + timedelta(minutes=2)


def test_client_guard_alternating_and_modal_lock():
    js = (ROOT / "frontend/assets/fsrs-grade.js").read_text()
    assert "isAlternatingBeforeDue" in js
    assert "grade_transitions" in js
    lookup = (ROOT / "frontend/src/content/lookup/index.html").read_text()
    assert "miniGradeLock" in lookup
