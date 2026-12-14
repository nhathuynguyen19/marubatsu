"""Sync custom word tro bai da xoa han khong duoc hong ca lo.

custom_words.lesson_id la FK NOT NULL sang lessons. May cu cache
con lesson_id cua bai Admin da xoa HAN roi sync push custom local
len thi FK violation -> 500, lo atomic hong ca progress/state di
kem, client retry nguyen lo mai khong qua (poison pill nhu #791
nhung duong custom). Bai khong con dong nao thi bo qua custom moi
do (khong null duoc, khong bia bai), progress tro client_id do bi
bo nhu custom khong ton tai, phan con lai van ghi. Bai con ke ca
xoa mem thi FK thoa, giu nguyen.
"""
from __future__ import annotations

import uuid

from app.services.sync import (
    CustomWordPushItem, ProgressPushItem, StatePushItem,
)
from tests.world import USER1, run, seed_basic, utc

GHOST_LESSON = uuid.uuid4()


def test_ghost_lesson_custom_skipped_rest_of_batch_saved():
    w = seed_basic()
    client_id = uuid.uuid4()
    out = run(w.sync.push(
        user_id=USER1,
        progress=[
            ProgressPushItem(
                custom_word_id=client_id, mastery_level="known",
                last_marked_at=utc(2026, 12, 10), reps=2,
            ),
            ProgressPushItem(
                word_id=w.w_takai.id, mastery_level="known",
                last_marked_at=utc(2026, 12, 10), reps=1,
            ),
        ],
        states=[StatePushItem(
            scope_key="A2-3", guide_seen=True,
            updated_at=utc(2026, 12, 10),
        )],
        custom_words=[CustomWordPushItem(
            client_id=client_id, lesson_id=GHOST_LESSON,
            written_form="猫", reading="ねこ", meaning="mèo",
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    # Custom ghost khong tao, progress cua no khong ghi.
    assert out.custom_words == []
    assert [r.word_id for r in out.progress] == [w.w_takai.id]
    # State cung lo van ghi.
    assert out.study_states[0].guide_seen is True


def test_soft_deleted_lesson_custom_kept():
    w = seed_basic()
    w.lesson_a1_l1.is_deleted = True
    client_id = uuid.uuid4()
    out = run(w.sync.push(
        user_id=USER1,
        progress=[ProgressPushItem(
            custom_word_id=client_id, mastery_level="known",
            last_marked_at=utc(2026, 12, 10), reps=2,
        )],
        states=[],
        custom_words=[CustomWordPushItem(
            client_id=client_id, lesson_id=w.lesson_a1_l1.id,
            written_form="猫", reading="ねこ", meaning="mèo",
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    assert [c.lesson_id for c in out.custom_words] == [w.lesson_a1_l1.id]
    assert [r.custom_word_id for r in out.progress] == [
        out.custom_words[0].id
    ]


def test_existing_pair_ghost_lesson_maps_to_existing():
    # Cap custom da co san: khong tao dong moi nen lesson ghost
    # khong cham FK; van anh xa client_id sang dong cu.
    w = seed_basic()
    first_id = uuid.uuid4()
    run(w.sync.push(
        user_id=USER1, progress=[], states=[],
        custom_words=[CustomWordPushItem(
            client_id=first_id, lesson_id=w.lesson_a1_l1.id,
            written_form="猫", reading="ねこ", meaning="mèo",
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    second_id = uuid.uuid4()
    out = run(w.sync.push(
        user_id=USER1,
        progress=[ProgressPushItem(
            custom_word_id=second_id, mastery_level="half",
            last_marked_at=utc(2026, 12, 11), reps=1,
        )],
        states=[],
        custom_words=[CustomWordPushItem(
            client_id=second_id, lesson_id=GHOST_LESSON,
            written_form="猫", reading="ねこ", meaning="mèo",
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    assert len(out.custom_words) == 1
    assert out.custom_words[0].lesson_id == w.lesson_a1_l1.id
    assert [r.custom_word_id for r in out.progress] == [
        out.custom_words[0].id
    ]
