from uuid import uuid4

from app.services.sync import CustomWordPushItem, ProgressPushItem
from tests.world import USER1, run, seed_basic, utc


def test_guest_local_custom_word_syncs_with_progress():
    w = seed_basic()
    client_id = uuid4()
    lesson_id = w.lesson_a1_l1.id
    out = run(
        w.sync.push(
            user_id=USER1,
            progress=[
                ProgressPushItem(
                    custom_word_id=client_id,
                    mastery_level="known",
                    last_marked_at=utc(2026, 12, 5),
                    reps=2,
                )
            ],
            states=[],
            mode="merge",
            custom_words=[
                CustomWordPushItem(
                    client_id=client_id,
                    lesson_id=lesson_id,
                    written_form="猫",
                    reading="ねこ",
                    meaning="mèo",
                )
            ],
        )
    )
    assert any(c.written_form == "猫" for c in out.custom_words)
    assert any(p.mastery_level == "known" for p in out.progress)
