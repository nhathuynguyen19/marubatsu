"""Lịch sử chấm lưu hết (Chủ tịch quyết 15/12/2026).

Exact-sequence: chấm trực tiếp -> retry cùng client_event_id ->
chấm tiếp; sync offline hai máy (sự kiện mới hơn tới trước, sự
kiện cũ hơn tới sau, gửi lại sự kiện đầu); xóa tài khoản xóa
lịch sử theo, tài khoản khác nguyên vẹn. Audit prune 90 ngày
không đụng grade_history.
"""

from __future__ import annotations

from pathlib import Path

from app.models import GradeHistory
from app.services.sync import ProgressPushItem
from tests.test_auth import PASSWORD, register_user
from tests.world import USER1, USER2, run, seed_basic, utc

ROOT = Path(__file__).resolve().parents[1]


def _history(w, user_id=USER1):
    rows = list(w.store.table(GradeHistory).values())
    return sorted(
        (r for r in rows if r.user_id == user_id),
        key=lambda r: (r.graded_at, r.client_event_id or ""),
    )


def test_direct_grade_retry_and_modal_source():
    w = seed_basic()
    run(w.grading.grade_word(
        user_id=USER1, word_id=w.w_akarui.id, grade="good",
        difficulty=5.0, stability=3.0, now=utc(2026, 12, 14),
        client_event_id="evt-1",
    ))
    # Retry cùng mã sự kiện: không nhân đôi lịch sử/tiến độ.
    retry = run(w.grading.grade_word(
        user_id=USER1, word_id=w.w_akarui.id, grade="good",
        difficulty=5.0, stability=3.0, now=utc(2026, 12, 16),
        client_event_id=" evt-1 ",
    ))
    assert retry.reps == 1
    # Chấm tiếp từ modal mini Tra cứu: nguồn riêng, before/after đúng.
    run(w.grading.grade_word(
        user_id=USER1, word_id=w.w_akarui.id, grade="again",
        difficulty=6.0, stability=1.0, now=utc(2026, 12, 17),
        client_event_id="evt-2", source="lookup_mini_modal",
    ))
    rows = _history(w)
    assert len(rows) == 2
    first, second = rows
    assert (first.grade, first.source) == ("good", "study_card")
    assert first.written_form_snapshot == "あかるい"
    assert first.mastery_before is None
    assert first.mastery_after == "known"
    assert (first.reps_before, first.reps_after) == (0, 1)
    assert first.difficulty_before is None
    assert float(first.difficulty_after) == 5.0
    assert (second.grade, second.source) == ("again", "lookup_mini_modal")
    assert (second.mastery_before, second.mastery_after) == (
        "known", "forgotten",
    )
    assert (second.reps_before, second.reps_after) == (1, 0)
    assert float(second.stability_before) == 3.0
    assert float(second.stability_after) == 1.0
    # Chỉ chủ tài khoản xem lịch sử của mình.
    assert len(run(w.grading.list_grade_history(USER1))) == 2
    assert run(w.grading.list_grade_history(USER2)) == []


def test_custom_grade_retry_same_event():
    w = seed_basic()
    from app.models import CustomWord
    import uuid

    custom = w.put(CustomWord(
        id=uuid.uuid4(), user_id=USER1, lesson_id=w.lesson_a1_l1.id,
        written_form="ねこ", reading="ねこ", meaning="mèo",
    ))
    for _ in range(2):
        row = run(w.grading.grade_custom_word(
            user_id=USER1, custom_word_id=custom.id, grade="hard",
            difficulty=5.0, stability=2.0, now=utc(2026, 12, 14),
            client_event_id="evt-custom-1",
        ))
    assert row.reps == 1
    rows = _history(w)
    assert len(rows) == 1
    assert rows[0].custom_word_id == custom.id
    assert rows[0].word_id is None
    assert rows[0].written_form_snapshot == "ねこ"


def test_sync_two_devices_keeps_every_event_once():
    w = seed_basic()

    def push(event_id, grade, mastery, reps, day):
        return run(w.sync.push(
            user_id=USER1,
            progress=[ProgressPushItem(
                word_id=w.w_akarui.id, mastery_level=mastery,
                last_marked_at=utc(2026, 12, day), reps=reps,
                difficulty=5.0, stability=3.0,
                ever_known=mastery == "known",
                grade=grade, client_event_id=event_id,
            )],
            states=[], slim=True,
        ))

    # Máy A chấm 12/12 sync trước; máy B chấm 10/12 sync sau;
    # gửi lại sự kiện A (retry) và sync thường không grade/event.
    push("evt-a", "good", "known", 1, 12)
    push("evt-b", "hard", "half", 1, 10)
    push("evt-a", "good", "known", 1, 12)
    run(w.sync.push(
        user_id=USER1,
        progress=[ProgressPushItem(
            word_id=w.w_takai.id, mastery_level="known",
            last_marked_at=utc(2026, 12, 12), reps=1,
            difficulty=5.0, stability=3.0, ever_known=True,
        )],
        states=[], slim=True,
    ))
    rows = _history(w)
    # Luat moi: event may B truoc han cua dong A bi chan, khong history.
    assert [r.client_event_id for r in rows] == ["evt-a"]
    assert all(r.source == "sync" for r in rows)
    progress = run(w.progress.get_by_user_word(USER1, w.w_akarui.id))
    assert progress.mastery_level == "known"
    assert progress.last_marked_at == utc(2026, 12, 12)


def test_delete_account_deletes_history_only_own():
    w = seed_basic()
    user = register_user(w, "history@example.com")
    other = register_user(w, "other@example.com")
    for uid, event in ((user.id, "evt-del"), (other.id, "evt-keep")):
        run(w.grading.grade_word(
            user_id=uid, word_id=w.w_akarui.id, grade="good",
            difficulty=5.0, stability=3.0, now=utc(2026, 12, 14),
            client_event_id=event,
        ))
    run(w.auth.delete_own_account(user_id=user.id, password=PASSWORD))
    assert _history(w, user.id) == []
    assert len(_history(w, other.id)) == 1


def test_model_fk_unique_and_prune_untouched():
    table = GradeHistory.__table__
    fk = {c.name: list(c.foreign_keys)[0].ondelete
          for c in table.columns if c.foreign_keys}
    assert fk == {
        "user_id": "CASCADE",
        "word_id": "SET NULL",
        "custom_word_id": "SET NULL",
    }
    uniques = {
        tuple(c.columns.keys())
        for c in table.constraints
        if c.__class__.__name__ == "UniqueConstraint"
    }
    assert ("user_id", "client_event_id") in uniques
    prune = (ROOT / "scripts/prune_audit_log.py").read_text()
    assert "grade_history" not in prune
    migrations = list((ROOT / "alembic/versions").glob("*grade_history*"))
    assert len(migrations) == 1
    assert 'down_revision = "a39b0c1d2e3f"' in migrations[0].read_text()
