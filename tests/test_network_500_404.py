"""Regression Network 13/12 21:35: PUT/push 500 + characters 404.

Đúng trình tự Chủ tịch gặp: chấm Chưa thuộc (grade 200) -> chuyển
từ, client PUT /study/states/study kèm guide_seen cấp trên (trước
đây TypeError guide_seen -> 500) -> POST /sync/push cùng tiến độ
(đua unique uq_learning_progress_user_word -> 500) -> hiện từ chứa
số fullwidth １ thì fetch nét /catalog/characters/１ -> 404.
"""

from __future__ import annotations

import pathlib
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError

from app.schemas import SaveStateIn, UserStudyStateOut
from app.services.sync import ProgressPushItem, StatePushItem
from tests.world import USER1, run, seed_basic, utc

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_put_state_with_guide_seen_like_client():
    w = seed_basic()
    body = SaveStateIn(
        current_word_id=w.w_akarui.id,
        current_course_id=w.course_a1_1.id,
        current_lesson_id=w.lesson_a1_l1.id,
        selected_lesson_ids=[w.lesson_a1_l1.id],
        guide_seen=True,
        checkpoint={"word_index": 1, "guide_seen": True},
        write_mode="guide",
    )
    # Router truyền exclude_unset thẳng vào service — không TypeError.
    state = run(
        w.study_state.save_state(
            USER1, "study", **body.model_dump(exclude_unset=True)
        )
    )
    assert state.checkpoint["guide_seen"] is True
    assert state.guide_seen is True
    out = UserStudyStateOut.model_validate(state)
    assert out.guide_seen is True
    # Cập nhật guide_seen riêng, không gửi checkpoint: vẫn gộp.
    state = run(w.study_state.save_state(USER1, "study", guide_seen=False))
    assert state.guide_seen is False
    assert state.checkpoint["word_index"] == 1


def test_push_same_progress_after_grade_no_duplicate():
    w = seed_basic()
    marked = utc(2026, 12, 13)
    # Grade đã chèn dòng progress trước (POST grade-word 200).
    w.progress_row(
        USER1, word=w.w_akarui, mastery_level="unknown",
        last_marked_at=marked, reps=0, ever_known=False,
    )
    item = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="unknown",
        last_marked_at=marked, reps=0, ever_known=False,
    )
    state = StatePushItem(
        scope_key="study", guide_seen=True,
        selected_lesson_ids=[w.lesson_a1_l1.id],
        checkpoint={"word_index": 2},
        updated_at=datetime.now(timezone.utc),
    )
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[state]))
    rows = [r for r in out.progress if r.word_id == w.w_akarui.id]
    assert len(rows) == 1
    saved = run(w.study_state.get_state(USER1, "study"))
    assert saved.guide_seen is True
    assert saved.selected_lesson_ids == [str(w.lesson_a1_l1.id)]


def test_push_retries_on_unique_race():
    w = seed_basic()
    marked = utc(2026, 12, 13)
    repo = w.sync._progress
    original = repo.add_range
    calls = {"n": 0}

    async def flaky_add_range(entities):
        calls["n"] += 1
        if calls["n"] == 1:
            # Mô phỏng grade/push khác vừa chèn cùng dòng giữa lúc
            # push đọc bản cũ và flush: unique violation ở DB thật.
            w.progress_row(
                USER1, word=w.w_akarui, mastery_level="unknown",
                last_marked_at=marked, reps=0, ever_known=False,
            )
            raise IntegrityError("INSERT", {}, Exception("unique"))
        return await original(entities)

    repo.add_range = flaky_add_range
    item = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="unknown",
        last_marked_at=marked, reps=0, ever_known=False,
    )
    out = run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    assert calls["n"] >= 1
    rows = [r for r in out.progress if r.word_id == w.w_akarui.id]
    assert len(rows) == 1


def test_stroke_fetch_skips_non_kanji_kana():
    study = (ROOT / "frontend/src/content/study/index.html").read_text(
        encoding="utf-8"
    )
    offline = (ROOT / "frontend/assets/offline-data.js").read_text(
        encoding="utf-8"
    )
    # Guard dải kanji/kana ở cả hai đường fetch nét; số fullwidth
    # (U+FF11) nằm ngoài mọi dải nên không còn GET -> 404.
    assert "0x3040" in study and "hasStroke" in study
    assert "function hasStrokeData" in offline
    assert offline.count("if (!hasStrokeData(ch))") == 2
    code = ord("１")
    assert not (
        0x3040 <= code <= 0x30FF
        or 0x3400 <= code <= 0x4DBF
        or 0x4E00 <= code <= 0x9FFF
        or 0xF900 <= code <= 0xFAFF
        or code in (0x3005, 0x3007)
    )


def test_push_queued_grade_awards_ranking_once():
    w = seed_basic()
    calls = []

    class StubRecorder:
        async def record_grade(self, **kw):
            calls.append(kw)
            return 10

    w.sync._ranking = StubRecorder()
    item = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="known",
        last_marked_at=utc(2026, 12, 13), reps=1, ever_known=True,
        grade="good", client_event_id="evt-queue-1",
    )
    run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    assert len(calls) == 1
    assert calls[0]["grade"] == "good"
    assert calls[0]["client_event_id"] == "evt-queue-1"
    assert calls[0]["existing_mastery"] is None
    # Đẩy lại cùng mốc (không mới hơn): không tính điểm lần nữa.
    run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    assert len(calls) == 1
    # Sync thường không grade/event: 0 điểm.
    plain = ProgressPushItem(
        word_id=w.w_takai.id, mastery_level="known",
        last_marked_at=utc(2026, 12, 13), reps=1, ever_known=True,
    )
    run(w.sync.push(user_id=USER1, progress=[plain], states=[]))
    assert len(calls) == 1
