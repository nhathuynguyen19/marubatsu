"""Regression: tu da cham quay lai sau reload (15/12/2026).

Chu trinh loi goc: Next qua W01 -> cham W02 Thuoc -> reload trong
900ms -> checkpoint word_id=W02 nhung deck_order da loai W02, restore
khong tim thay word_id nen roi ve dau deck W01 (tu da qua). Cung dot:
sync-modal bo session_requeue_* khi push/normalize nen 50-50/Quen mat
dau buoi sau sync + reload.

QA exact-sequence Playwright (18/18, 9 to hop co/sang-toi/Minimal):
kiem-thu-scripts/qa-study-reload-graded-return-final-20261215.py
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
SYNC = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
CONTENT_ONLY = (ROOT / "frontend/content-only/study.html").read_text(encoding="utf-8")


def test_checkpoint_records_resume_successor_after_known_grade():
    assert "resume_word_id: resumeWord ? resumeWord.id : null" in STUDY
    assert "resume_at_end:" in STUDY
    # checkpoint gui server mang theo resume + session
    assert "resume_word_id: studyState.resume_word_id || null" in STUDY
    assert "session_requeue_counts: studyState.session_requeue_counts" in STUDY


def test_restore_resolves_successor_not_deck_head():
    assert "function resolveRestoreIndex(target)" in STUDY
    body = STUDY.split("function resolveRestoreIndex(target)")[1].split(
        "function persistRestoredPositionLocal")[0]
    # resume thang word_id da loai khoi deck_order
    assert "target.resume_word_id || target.word_id" in body
    # het deck -> panel het buoi, khong quay dau deck
    assert "if (target.resume_at_end) return words.length;" in body
    # checkpoint cu chua co resume: word_index la diem chen successor
    assert "Math.min(Math.max(target.word_index, 0), words.length)" in body
    # applyQueue + applyRestoredPosition cung dung mot duong resolve
    assert STUDY.count("resolveRestoreIndex(target)") >= 3


def test_partial_restore_does_not_overwrite_resume_checkpoint():
    assert "pendingRestoreWordId = target.resume_word_id" in STUDY
    assert "!pendingRestoreWordId && (!target || !target.word_id || targetFound)" in STUDY
    # catalog ve du: ap successor that + render lai the provisional
    assert "if (pendingRestoreWordId) currentId = pendingRestoreWordId;" in STUDY
    assert "provisional partial -> successor that" in STUDY


def test_session_requeue_survives_sync_push_and_normalize():
    # push checkpoint mang session/counts/resume
    assert "session_requeue_counts: studyState.session_requeue_counts || {}" in SYNC
    assert "session_pending_requeue: studyState.session_pending_requeue || null" in SYNC
    assert "resume_word_id: studyState.resume_word_id || null" in SYNC
    # normalize state server giu session/counts/resume
    assert "cp.session_requeue_counts" in SYNC
    assert "cp.session_pending_requeue" in SYNC
    assert "cp.resume_word_id || row.resume_word_id" in SYNC


def test_merge_keeps_local_progress_local_first():
    assert "keepLocalProgress ? readGradeCache() : {}" in SYNC
    assert SYNC.count("applyFullToLocal(merged, true, uid, true)") == 2


def test_generated_pages_carry_the_fix():
    for text in (GENERATED, CONTENT_ONLY):
        assert "resolveRestoreIndex" in text
        assert "resume_word_id" in text
