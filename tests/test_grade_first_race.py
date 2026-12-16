"""Regression race chấm lần đầu: thua race không thành 500.

Cùng lớp bug race #943/#944/#945 (16/12/2026): ``grade_word`` /
``grade_custom_word`` đọc tiến độ ``for_update`` — chưa có dòng thì
không khóa được gì. Hai máy / bấm đúp cùng chấm một từ chưa từng
chấm: cả hai thấy ``existing is None``, cùng insert
``learning_progress``; người thua ném IntegrityError thô -> 500,
thay vì đọc lại dòng người thắng rồi để dedupe client_event_id /
chống spam trước hạn quyết như đường thường. Race cùng
client_event_id ở ``grade_history`` (unique user+event) cũng vậy.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.services.errors import ConflictError

from app.models import GradeHistory, LearningProgress
from tests.world import USER1, run, seed_basic, utc


def _integrity(constraint: str) -> IntegrityError:
    orig = Exception(
        "duplicate key value violates unique constraint "
        f'"{constraint}"'
    )
    orig.constraint_name = constraint  # type: ignore[attr-defined]
    return IntegrityError("INSERT ...", {}, orig)


def _winner_progress(w, *, word_id=None, custom_word_id=None):
    return w.put(
        LearningProgress(
            id=uuid.uuid4(),
            user_id=USER1,
            word_id=word_id,
            custom_word_id=custom_word_id,
            mastery_level="known",
            last_marked_at=utc(2026, 12, 16),
            reps=1,
            difficulty=5.0,
            stability=3.0,
            ever_known=True,
            updated_at=utc(2026, 12, 16),
        )
    )


def _winner_history(w, *, word_id=None, custom_word_id=None, event="evt-race"):
    return w.put(
        GradeHistory(
            id=uuid.uuid4(),
            user_id=USER1,
            word_id=word_id,
            custom_word_id=custom_word_id,
            written_form_snapshot="明るい",
            reading_snapshot="あかるい",
            grade="good",
            mastery_before=None,
            mastery_after="known",
            difficulty_before=None,
            difficulty_after=5.0,
            stability_before=None,
            stability_after=3.0,
            reps_before=0,
            reps_after=1,
            source="study_card",
            client_event_id=event,
            graded_at=utc(2026, 12, 16),
        )
    )


def test_first_grade_word_race_same_event_returns_winner():
    w = seed_basic()
    winner = _winner_progress(w, word_id=w.w_akarui.id)
    _winner_history(w, word_id=w.w_akarui.id)
    # Kiểm trước của người thua đã thấy trống (mô phỏng bằng cách
    # chỉ lộ dòng người thắng từ lúc add): giấu dòng tới khi add.
    rows = w.store.table(LearningProgress)
    rows.pop(winner.id)

    async def add(entity):
        rows[winner.id] = winner
        raise _integrity("uq_learning_progress_user_word")

    w.progress.add = add
    row = run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=w.w_akarui.id,
            grade="good",
            difficulty=5.0,
            stability=3.0,
            now=utc(2026, 12, 16),
            client_event_id="evt-race",
        )
    )
    assert row.id == winner.id
    assert (row.mastery_level, row.reps) == ("known", 1)
    assert len(rows) == 1
    history = w.store.table(GradeHistory)
    assert len(history) == 1


def test_first_grade_custom_word_race_no_500_single_row():
    w = seed_basic()
    custom = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="ねこ",
            reading="ねこ",
            meaning="mèo",
        )
    ).custom_word
    winner = _winner_progress(w, custom_word_id=custom.id)
    _winner_history(w, custom_word_id=custom.id, event="evt-winner")
    rows = w.store.table(LearningProgress)
    rows.pop(winner.id)

    async def add(entity):
        rows[winner.id] = winner
        raise _integrity("uq_learning_progress_user_custom_word")

    w.progress.add = add
    with pytest.raises(ConflictError):
        run(w.grading.grade_custom_word(
            user_id=USER1, custom_word_id=custom.id, grade="good",
            difficulty=5.0, stability=3.0, now=utc(2026, 12, 16),
            client_event_id="evt-loser"))
    # Thua race truoc han: 409 sach, khong 500, 1 dong nguoi thang.
    assert (winner.mastery_level, winner.reps) == ("known", 1)
    assert len(rows) == 1


def test_grade_history_event_race_same_event_idempotent():
    w = seed_basic()
    first = run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=w.w_akarui.id,
            grade="good",
            difficulty=5.0,
            stability=3.0,
            now=utc(2026, 12, 14),
            client_event_id="evt-first",
        )
    )
    assert first.reps == 1
    # Người thắng của event evt-race đã ghi lịch sử nhưng kiểm
    # dedupe của người thua chạy trước lúc dòng lộ ra.
    winner = _winner_history(w, word_id=w.w_akarui.id)
    history = w.store.table(GradeHistory)
    history.pop(winner.id)
    orig_add = w.grade_history.add_if_absent
    calls = {"n": 0}

    async def add_if_absent(row):
        calls["n"] += 1
        if calls["n"] == 1:
            history[winner.id] = winner
            # Rollback thật sẽ hoàn nguyên mutation tiến độ trong
            # transaction thua race; fake không tự hoàn nên mô phỏng.
            first.reps = 1
            first.last_marked_at = utc(2026, 12, 14)
            raise _integrity("uq_grade_history_user_event")
        return await orig_add(row)

    w.grade_history.add_if_absent = add_if_absent
    row = run(
        w.grading.grade_word(
            user_id=USER1,
            word_id=w.w_akarui.id,
            grade="good",
            difficulty=5.0,
            stability=3.0,
            now=utc(2026, 12, 17),
            client_event_id="evt-race",
        )
    )
    # Retry đọc lại thấy event đã ghi: tiến độ giữ nguyên lần đầu.
    assert row.reps == 1
    assert row.last_marked_at == utc(2026, 12, 14)
