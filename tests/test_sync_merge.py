"""Test che do gop dong bo luc dang nhap — POST /sync/push mode=merge
(Q4, §6.4.1 trong ke-hoach-cache-server.md).

Chi test service o day (khong import app.main): router test nam o
tests/test_routers.py (xep sau integration). Luat gop theo tung
truong: mastery_level / difficulty / stability lay ban moi nhat,
last_marked_at lay MAX, reps lay MAX (ngoai le: mastery moi nhat la
forgotten thi reps lay theo ben moi nhat = 0), ever_known OR, dong bo
TAT CA cac dong progress (khong loc). /sync/push mac dinh van
newer-wins — mode="merge" chi dung cho lan dong bo luc dang nhap
qua modal.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.services.errors import ValidationError
from app.services.sync import ProgressPushItem
from tests.world import USER1, USER2, run, seed_basic, utc


def _prog(*, word=None, custom_word=None, mastery="known", marked=None, **kw):
    return ProgressPushItem(
        word_id=word.id if word else None,
        custom_word_id=custom_word.id if custom_word else None,
        mastery_level=mastery,
        last_marked_at=marked or utc(2026, 12, 5),
        **kw,
    )


def _merge(w, user_id, progress):
    return run(
        w.sync.push(
            user_id=user_id, progress=progress, states=[], mode="merge"
        )
    )


def test_merge_new_progress_inserts():
    w = seed_basic()
    out = _merge(w, USER1, [_prog(word=w.w_akarui, reps=2)])
    assert len(out.progress) == 1
    row = out.progress[0]
    assert row.word_id == w.w_akarui.id
    assert row.mastery_level == "known"
    assert row.reps == 2
    assert row.user_id == USER1


def test_merge_client_newer_takes_newest_fields():
    w = seed_basic()
    w.progress_row(
        USER1,
        word=w.w_akarui,
        mastery_level="known",
        last_marked_at=utc(2026, 12, 1),
        reps=2,
        difficulty=5.0,
        stability=3.0,
        ever_known=True,
    )
    out = _merge(
        w,
        USER1,
        [
            _prog(
                word=w.w_akarui,
                mastery="half",
                marked=utc(2026, 12, 5),
                reps=4,
                difficulty=6.0,
                stability=4.0,
                ever_known=False,
            )
        ],
    )
    assert len(out.progress) == 1
    row = out.progress[0]
    assert row.mastery_level == "half"
    assert row.last_marked_at == utc(2026, 12, 5)
    assert row.reps == 4
    assert row.difficulty == 6.0
    assert row.stability == 4.0
    assert row.ever_known is True


def test_merge_server_newer_keeps_newest_fields_but_reps_max():
    w = seed_basic()
    w.progress_row(
        USER1,
        word=w.w_akarui,
        mastery_level="known",
        last_marked_at=utc(2026, 12, 5),
        reps=3,
        difficulty=5.0,
        stability=3.0,
        ever_known=False,
    )
    out = _merge(
        w,
        USER1,
        [
            _prog(
                word=w.w_akarui,
                mastery="half",
                marked=utc(2026, 12, 1),
                reps=7,
                difficulty=8.0,
                stability=9.0,
                ever_known=True,
            )
        ],
    )
    assert len(out.progress) == 1
    row = out.progress[0]
    # Mastery / difficulty / stability lay ben moi nhat (server).
    assert row.mastery_level == "known"
    assert row.difficulty == 5.0
    assert row.stability == 3.0
    assert row.last_marked_at == utc(2026, 12, 5)
    # Reps lay MAX ca 2 ben (client cu hon nhung reps cao hon).
    assert row.reps == 7
    assert row.ever_known is True


def test_merge_forgotten_exception_client_newer():
    w = seed_basic()
    w.progress_row(
        USER1,
        word=w.w_akarui,
        mastery_level="known",
        last_marked_at=utc(2026, 12, 1),
        reps=7,
        ever_known=True,
    )
    out = _merge(
        w,
        USER1,
        [
            _prog(
                word=w.w_akarui,
                mastery="forgotten",
                marked=utc(2026, 12, 5),
                reps=0,
                ever_known=True,
            )
        ],
    )
    row = out.progress[0]
    assert row.mastery_level == "forgotten"
    # Khong lay MAX (7) — tu vua cham again thi reps ve 0.
    assert row.reps == 0
    assert row.last_marked_at == utc(2026, 12, 5)


def test_merge_forgotten_exception_server_newer():
    w = seed_basic()
    w.progress_row(
        USER1,
        word=w.w_akarui,
        mastery_level="forgotten",
        last_marked_at=utc(2026, 12, 5),
        reps=0,
        ever_known=True,
    )
    out = _merge(
        w,
        USER1,
        [
            _prog(
                word=w.w_akarui,
                mastery="known",
                marked=utc(2026, 12, 1),
                reps=9,
                ever_known=True,
            )
        ],
    )
    row = out.progress[0]
    assert row.mastery_level == "forgotten"
    assert row.reps == 0
    assert row.last_marked_at == utc(2026, 12, 5)


def test_merge_equal_timestamp_server_wins():
    w = seed_basic()
    w.progress_row(
        USER1,
        word=w.w_akarui,
        mastery_level="known",
        last_marked_at=utc(2026, 12, 5),
        reps=3,
        difficulty=5.0,
        stability=3.0,
    )
    out = _merge(
        w,
        USER1,
        [
            _prog(
                word=w.w_akarui,
                mastery="half",
                marked=utc(2026, 12, 5),
                reps=9,
                difficulty=8.0,
                stability=9.0,
            )
        ],
    )
    row = out.progress[0]
    # Bang moc thi DB thang cho mastery / difficulty / stability.
    assert row.mastery_level == "known"
    assert row.difficulty == 5.0
    assert row.stability == 3.0
    assert row.last_marked_at == utc(2026, 12, 5)
    # Reps van lay MAX (khong phu thuoc ben thang).
    assert row.reps == 9


def test_merge_server_only_row_kept():
    w = seed_basic()
    w.progress_row(
        USER1,
        word=w.w_takai,
        mastery_level="known",
        last_marked_at=utc(2026, 12, 5),
        reps=2,
    )
    out = _merge(w, USER1, [_prog(word=w.w_akarui)])
    assert len(out.progress) == 2
    kept = [r for r in out.progress if r.word_id == w.w_takai.id][0]
    assert kept.mastery_level == "known"
    assert kept.reps == 2
    assert kept.last_marked_at == utc(2026, 12, 5)


def test_merge_all_mastery_levels_no_filter():
    w = seed_basic()
    out = _merge(
        w,
        USER1,
        [
            _prog(word=w.w_akarui, mastery="unknown", reps=0),
            _prog(word=w.w_takai, mastery="forgotten", reps=0),
        ],
    )
    assert len(out.progress) == 2
    by_word = {r.word_id: r for r in out.progress}
    assert by_word[w.w_akarui.id].mastery_level == "unknown"
    assert by_word[w.w_takai.id].mastery_level == "forgotten"


def test_merge_ever_known_or():
    w = seed_basic()
    # Server False + client True -> True.
    w.progress_row(
        USER1, word=w.w_akarui, ever_known=False,
        last_marked_at=utc(2026, 12, 1),
    )
    # Server True + client False -> True.
    w.progress_row(
        USER1, word=w.w_takai, ever_known=True,
        last_marked_at=utc(2026, 12, 1),
    )
    out = _merge(
        w,
        USER1,
        [
            _prog(
                word=w.w_akarui, marked=utc(2026, 12, 5),
                ever_known=True,
            ),
            _prog(
                word=w.w_takai, marked=utc(2026, 12, 5),
                ever_known=False,
            ),
        ],
    )
    by_word = {r.word_id: r for r in out.progress}
    assert by_word[w.w_akarui.id].ever_known is True
    assert by_word[w.w_takai.id].ever_known is True


def test_merge_custom_word_own():
    w = seed_basic()
    mine = w.custom_word(
        USER1, w.lesson_a1_l1, "あさ", "asa", "buổi sáng"
    )
    w.progress_row(
        USER1,
        custom_word=mine,
        mastery_level="half",
        last_marked_at=utc(2026, 12, 1),
        reps=1,
    )
    out = _merge(
        w,
        USER1,
        [
            _prog(
                custom_word=mine,
                mastery="known",
                marked=utc(2026, 12, 5),
                reps=4,
            )
        ],
    )
    assert len(out.progress) == 1
    row = out.progress[0]
    assert row.custom_word_id == mine.id
    assert row.mastery_level == "known"
    assert row.reps == 4


def test_merge_skips_missing_word_and_foreign_custom_word():
    w = seed_basic()
    other_custom = w.custom_word(
        USER2, w.lesson_a1_l1, "よる", "yoru", "đêm"
    )
    out = _merge(
        w,
        USER1,
        [
            ProgressPushItem(
                word_id=uuid4(),
                mastery_level="known",
                last_marked_at=utc(2026, 12, 5),
            ),
            _prog(custom_word=other_custom),
        ],
    )
    assert out.progress == []


def test_merge_invalid_mode():
    w = seed_basic()
    with pytest.raises(ValidationError):
        run(
            w.sync.push(
                user_id=USER1,
                progress=[_prog(word=w.w_akarui)],
                states=[],
                mode="sai",
            )
        )


def test_push_default_still_newer_wins():
    w = seed_basic()
    w.progress_row(
        USER1,
        word=w.w_akarui,
        mastery_level="known",
        last_marked_at=utc(2026, 12, 5),
        reps=2,
    )
    # Khong truyen mode: ban client cu hon, reps cao hon, khong doi
    # duoc dong server (newer-wins toan dong nhu cu).
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                _prog(
                    word=w.w_akarui,
                    mastery="forgotten",
                    marked=utc(2026, 12, 1),
                    reps=9,
                )
            ],
            states=[],
        )
    )
    assert len(out.progress) == 1
    row = out.progress[0]
    assert row.mastery_level == "known"
    assert row.reps == 2
    assert row.last_marked_at == utc(2026, 12, 5)


def test_merge_state_still_newer_wins():
    w = seed_basic()
    out = _merge(w, USER1, [])
    assert out.study_states == []
    from app.services.sync import StatePushItem

    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[],
            states=[
                StatePushItem(
                    scope_key="A1-1",
                    current_word_id=w.w_akarui.id,
                    write_mode="guide",
                    updated_at=utc(2026, 12, 5),
                )
            ],
            mode="merge",
        )
    )
    assert len(out.study_states) == 1
    assert out.study_states[0].write_mode == "guide"
    # State cu hon o mode merge van khong ghi de (newer-wins).
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[],
            states=[
                StatePushItem(
                    scope_key="A1-1",
                    current_word_id=w.w_takai.id,
                    write_mode="free",
                    updated_at=utc(2026, 12, 1),
                )
            ],
            mode="merge",
        )
    )
    assert out.study_states[0].current_word_id == w.w_akarui.id
    assert out.study_states[0].write_mode == "guide"


def test_merge_timezone_offset_same_instant_server_wins():
    """Mốc lệch giờ cùng thời điểm tuyệt đối: DB thắng, FSRS giữ."""
    from datetime import datetime, timedelta, timezone

    w = seed_basic()
    server_time = utc(2026, 12, 5)
    w.progress_row(
        USER1,
        word=w.w_akarui,
        mastery_level="known",
        last_marked_at=server_time,
        reps=5,
        difficulty=4.0,
        stability=10.0,
        ever_known=True,
    )
    client_time = server_time.astimezone(
        timezone(timedelta(hours=7))
    )
    out = _merge(
        w,
        USER1,
        [
            _prog(
                word=w.w_akarui,
                mastery="forgotten",
                marked=client_time,
                reps=0,
                difficulty=9.0,
                stability=1.0,
            )
        ],
    )
    row = out.progress[0]
    assert row.mastery_level == "known"
    assert row.reps == 5
    assert row.difficulty == 4.0
    assert row.stability == 10.0


def test_merge_all_levels_timezone_newer_client():
    """known/unknown/half/forgotten client mới hơn đều thắng."""
    from datetime import timedelta, timezone

    for mastery in ("known", "unknown", "half", "forgotten"):
        w = seed_basic()
        w.progress_row(
            USER1,
            word=w.w_akarui,
            mastery_level="known",
            last_marked_at=utc(2026, 12, 5),
            reps=5,
            difficulty=4.0,
            stability=10.0,
            ever_known=True,
        )
        client_time = utc(2026, 12, 6).astimezone(
            timezone(timedelta(hours=7))
        )
        out = _merge(
            w,
            USER1,
            [
                _prog(
                    word=w.w_akarui,
                    mastery=mastery,
                    marked=client_time,
                    reps=1,
                    difficulty=6.0,
                    stability=3.0,
                )
            ],
        )
        row = out.progress[0]
        assert row.mastery_level == mastery
        assert row.difficulty == 6.0
        assert row.stability == 3.0
        assert row.reps == (1 if mastery == "forgotten" else 5)


def test_sync_clamp_future_and_ever_known_or():
    """Mốc tương lai xa kẹp server+5p, ever_known OR giữ true."""
    from datetime import datetime, timedelta, timezone

    w = seed_basic()
    future = datetime.now(timezone.utc) + timedelta(days=365)
    out = _merge(
        w,
        USER1,
        [_prog(word=w.w_akarui, marked=future, ever_known=True)],
    )
    row = out.progress[0]
    assert row.last_marked_at <= datetime.now(timezone.utc) + timedelta(
        minutes=6
    )
    assert row.ever_known is True
