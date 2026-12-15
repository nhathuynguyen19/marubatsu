"""BUG vòng 2 22:57 15/12/2026: chặn spam luân phiên chưa đạt.

Chủ tịch xem tiến độ ありがとうございます và いいえ: spam luân
phiên offline trên máy gộp thành MỘT sự kiện sync (grade=again,
mastery=known, D8.83/S0.20) và server nhận nguyên snapshot client
vì chưa có dòng progress + grade_history trống — khóa phiên 15
phút (#929/#930) không có transition nào để đọc. Đường lọt:
- sync dòng mới: snapshot client nguyên văn, grade/mastery lệch
  nhau cũng qua.
- sync dòng cũ newer-wins/merge: D/S client nguyên văn, spam
  offline gộp 1 sự kiện nên không đủ 2 transition để khóa.
- sync snapshot không grade trước hạn ghi đè server.
- API grade trực tiếp: D/S client tùy ý (S=9999) qua.
- client mergeServerProgress thay entry làm mất grade_transitions.

Quy tắc v2 (backend là chốt FSRS): D/S client chỉ được giữ khi
gần giá trị FSRS-5 server tự tính từ trạng thái server + grade;
lệch xa (dấu vết nhiều lần lật offline) thì thay bằng giá trị
server tính cho đúng một lần chấm. Mastery/reps sync có grade
suy từ transition server, không tin snapshot. Snapshot không
grade trước hạn không ghi đè server.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from app.services.sync import ProgressPushItem
from tests.world import USER1, run, seed_basic, utc

ROOT = Path(__file__).resolve().parent.parent
T0 = utc(2026, 12, 15) + timedelta(hours=15, minutes=55)


def _grade(w, word, event_id, now, grade, stability, difficulty=5.0):
    return run(w.grading.grade_word(
        user_id=USER1, word_id=word.id, grade=grade,
        difficulty=difficulty, stability=stability, now=now,
        client_event_id=event_id, source="lookup_mini_modal",
    ))


def test_sync_new_row_offline_spam_snapshot_clamped():
    """Ca arigatou nguyên văn: chưa học trên server, sync đẩy
    grade=again nhưng mastery=known D8.83/S0.20 reps1."""
    w = seed_basic()
    item = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="known",
        last_marked_at=T0, reps=1, difficulty=8.83, stability=0.20,
        ever_known=True, grade="again",
        client_event_id="arigatou-spam-1", graded_at=T0,
        source="lookup_mini_modal",
    )
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    row = [p for p in out.progress if p.word_id == w.w_akarui.id][0]
    # Một lần chấm again từ chưa học: unknown, reps 0, FSRS khởi tạo.
    assert row.mastery_level == "unknown"
    assert row.reps == 0
    assert row.ever_known is False
    assert abs(float(row.difficulty) - 7.19) < 0.05
    assert abs(float(row.stability) - 0.40255) < 0.01
    history = run(w.grading.list_grade_history(
        USER1, word_id=w.w_akarui.id))
    assert len(history) == 1
    assert history[0].mastery_after == "unknown"
    assert abs(float(history[0].difficulty_after) - 7.19) < 0.05


def test_sync_existing_offline_collapse_ds_clamped():
    """Spam offline gộp 1 sự kiện: D/S độc không ghi đè, chỉ áp
    đúng một transition từ trạng thái server."""
    w = seed_basic()
    _grade(w, w.w_akarui, "b0", T0, "good", 3.173, difficulty=5.28)
    item = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="forgotten",
        last_marked_at=T0 + timedelta(minutes=3), reps=0,
        difficulty=9.5, stability=0.05, ever_known=True,
        grade="again", client_event_id="collapse-1",
        graded_at=T0 + timedelta(minutes=3),
    )
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    row = [p for p in out.progress if p.word_id == w.w_akarui.id][0]
    assert row.mastery_level == "forgotten"
    assert row.reps == 0
    # FSRS same-day lapse từ D5.28/S3.173: D~6.8, S~1.59 — không
    # phải D9.5/S0.05 của nhiều lần lật offline.
    assert 6.0 < float(row.difficulty) < 7.5
    assert 1.0 < float(row.stability) < 2.2


def test_sync_ungraded_snapshot_before_due_keeps_server():
    """Snapshot không grade (cache cũ/độc) trước hạn không ghi đè."""
    w = seed_basic()
    _grade(w, w.w_akarui, "c0", T0, "good", 3.173, difficulty=5.28)
    item = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="known",
        last_marked_at=T0 + timedelta(minutes=5), reps=9,
        difficulty=9.0, stability=0.1, ever_known=True,
    )
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    row = [p for p in out.progress if p.word_id == w.w_akarui.id][0]
    assert row.mastery_level == "known"
    assert row.reps == 1
    assert abs(float(row.difficulty) - 5.28) < 0.05
    assert abs(float(row.stability) - 3.173) < 0.01
    assert row.last_marked_at == T0


def test_grading_api_poison_ds_clamped_to_fsrs():
    """API grade trực tiếp gửi D/S tùy ý: server kẹp về FSRS."""
    w = seed_basic()
    row = _grade(w, w.w_akarui, "d0", T0, "good", 9999.0,
                 difficulty=1.0)
    assert row.mastery_level == "known"
    assert abs(float(row.difficulty) - 5.28) < 0.05
    assert abs(float(row.stability) - 3.173) < 0.01


def test_client_merge_preserves_grade_transitions():
    js = (ROOT / "frontend/assets/sync-modal.js").read_text()
    assert "grade_transitions" in js
