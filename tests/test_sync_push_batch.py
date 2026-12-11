"""Test sync push theo lô — parity newer-wins/merge với bản từng mục.

Push nay gom query: kiểm từ RAM/IN, 1 SELECT tiến độ cũ theo đích,
ghi bulk add_range/update_range. Các test này khóa ngữ nghĩa phải
giữ nguyên: mục cũ hơn/bằng mốc không ghi đè, từ không tồn tại và
từ tự tạo của user khác bị bỏ qua, trùng đích trong cùng lô xử lý
tuần tự, merge Q4 (reps MAX, forgotten lấy reps bên mới nhất,
ever_known OR, bằng mốc DB thắng), và không còn query từng mục.
"""

from __future__ import annotations

from uuid import uuid4

from app.services.sync import ProgressPushItem
from tests.world import USER1, USER2, run, seed_basic, utc


def _prog(*, word=None, custom=None, word_id=None, mastery="known",
          marked=None, **kw):
    return ProgressPushItem(
        word_id=word.id if word else word_id,
        custom_word_id=custom.id if custom else None,
        mastery_level=mastery,
        last_marked_at=marked or utc(2026, 12, 5),
        **kw,
    )


def _by_word(rows, word):
    return next(r for r in rows if r.word_id == word.id)


def test_batch_newer_wins_mixed():
    w = seed_basic()
    w.progress_row(
        USER1, word=w.w_akarui, mastery_level="known",
        last_marked_at=utc(2026, 12, 5), reps=3,
    )
    custom_mine = w.custom_word(USER1, w.lesson_a1_l1, "新規語", "しんきご")
    custom_other = w.custom_word(USER2, w.lesson_a1_l1, "よそ語", "よそご")
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                # Cũ hơn server: giữ nguyên.
                _prog(word=w.w_akarui, mastery="forgotten",
                      marked=utc(2026, 12, 1), reps=0),
                # Mới: tạo dòng.
                _prog(word=w.w_takai, mastery="half",
                      marked=utc(2026, 12, 6), reps=2),
                # Từ không tồn tại: bỏ qua.
                _prog(word_id=uuid4(), marked=utc(2026, 12, 6)),
                # Từ tự tạo của user khác: bỏ qua.
                _prog(custom=custom_other, marked=utc(2026, 12, 6)),
                # Từ tự tạo của mình: tạo dòng.
                _prog(custom=custom_mine, marked=utc(2026, 12, 6)),
            ],
            states=[],
        )
    )
    assert len(out.progress) == 3
    akarui = _by_word(out.progress, w.w_akarui)
    assert akarui.mastery_level == "known" and akarui.reps == 3
    takai = _by_word(out.progress, w.w_takai)
    assert takai.mastery_level == "half" and takai.reps == 2
    assert any(
        r.custom_word_id == custom_mine.id for r in out.progress
    )


def test_batch_duplicate_target_sequential():
    w = seed_basic()
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                _prog(word=w.w_akarui, mastery="known",
                      marked=utc(2026, 12, 5), reps=1),
                _prog(word=w.w_akarui, mastery="forgotten",
                      marked=utc(2026, 12, 7), reps=0),
            ],
            states=[],
        )
    )
    assert len(out.progress) == 1
    row = out.progress[0]
    assert row.mastery_level == "forgotten" and row.reps == 0
    assert row.last_marked_at == utc(2026, 12, 7)
    # Đẩy tiếp bản cũ hơn dòng vừa tạo trong lô trước: không ghi đè.
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                _prog(word=w.w_akarui, mastery="half",
                      marked=utc(2026, 12, 6), reps=4)
            ],
            states=[],
        )
    )
    assert len(out.progress) == 1
    assert out.progress[0].mastery_level == "forgotten"


def test_batch_merge_forgotten_reps_and_max():
    w = seed_basic()
    row = w.progress_row(
        USER1, word=w.w_akarui, mastery_level="known",
        last_marked_at=utc(2026, 12, 5), reps=5,
        difficulty=5.0, stability=3.0,
    )
    row.ever_known = True
    w.progress_row(
        USER1, word=w.w_takai, mastery_level="half",
        last_marked_at=utc(2026, 12, 7), reps=2,
    )
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                _prog(word=w.w_akarui, mastery="forgotten",
                      marked=utc(2026, 12, 7), reps=0,
                      difficulty=7.0, stability=1.0,
                      ever_known=False),
                _prog(word=w.w_takai, mastery="known",
                      marked=utc(2026, 12, 5), reps=9,
                      ever_known=True),
            ],
            states=[],
            mode="merge",
        )
    )
    akarui = _by_word(out.progress, w.w_akarui)
    assert akarui.mastery_level == "forgotten"
    assert akarui.reps == 0  # forgotten: reps bên mới nhất, không MAX
    assert akarui.difficulty == 7.0 and akarui.stability == 1.0
    assert akarui.ever_known is True  # OR giữ True
    assert akarui.last_marked_at == utc(2026, 12, 7)
    takai = _by_word(out.progress, w.w_takai)
    assert takai.mastery_level == "half"  # DB mới hơn thắng mastery
    assert takai.reps == 9  # MAX hai bên
    assert takai.ever_known is True
    assert takai.last_marked_at == utc(2026, 12, 7)


def test_batch_equal_timestamp_keeps_server():
    w = seed_basic()
    row = w.progress_row(
        USER1, word=w.w_akarui, mastery_level="known",
        last_marked_at=utc(2026, 12, 5), reps=3,
    )
    row.ever_known = True
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                _prog(word=w.w_akarui, mastery="forgotten",
                      marked=utc(2026, 12, 5), reps=0)
            ],
            states=[],
        )
    )
    assert out.progress[0].mastery_level == "known"
    assert out.progress[0].reps == 3
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                _prog(word=w.w_akarui, mastery="forgotten",
                      marked=utc(2026, 12, 5), reps=0,
                      ever_known=False)
            ],
            states=[],
            mode="merge",
        )
    )
    # Bằng mốc DB thắng mastery; ever_known OR vẫn giữ True.
    assert out.progress[0].mastery_level == "known"
    assert out.progress[0].ever_known is True


def test_batch_no_per_item_repo_queries():
    w = seed_basic()
    calls = {"targets": 0}

    async def forbidden(*args, **kwargs):
        raise AssertionError("push theo lô không được query từng mục")

    original = w.progress.list_by_user_targets

    async def counting_targets(*args, **kwargs):
        calls["targets"] += 1
        return await original(*args, **kwargs)

    w.progress.get_by_user_word = forbidden
    w.progress.get_by_user_custom_word = forbidden
    w.progress.list_by_user_targets = counting_targets
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                _prog(word=w.w_akarui, marked=utc(2026, 12, 6)),
                _prog(word=w.w_takai, marked=utc(2026, 12, 6)),
            ],
            states=[],
        )
    )
    assert len(out.progress) == 2
    assert calls["targets"] == 1
