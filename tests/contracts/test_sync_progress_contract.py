"""Stage-0 contract: sync/progress merge exact sequences."""
from __future__ import annotations
from app.services.sync import ProgressPushItem
from tests.world import USER1, run, seed_basic, utc

def _item(word, mastery, marked, **kw):
    return ProgressPushItem(word_id=word.id, mastery_level=mastery,
                            last_marked_at=marked, **kw)
def _push(w, items, mode="merge"):
    return run(w.sync.push(user_id=USER1, progress=items, states=[], mode=mode))

def test_contract_grade_then_second_device_pull_converges():
    w = seed_basic()
    _push(w, [_item(w.w_akarui, "known", utc(2026,12,5), reps=3, ever_known=True)])
    out = _push(w, [_item(w.w_akarui, "half", utc(2026,12,4), reps=1)])
    row = out.progress[0]
    assert row.mastery_level == "known" and row.reps == 3 and row.ever_known

def test_contract_forgotten_newest_resets_reps_but_keeps_ever_known():
    w = seed_basic()
    w.progress_row(USER1, word=w.w_akarui, mastery_level="known",
                   last_marked_at=utc(2026,12,1), reps=5, ever_known=True)
    out = _push(w, [_item(w.w_akarui, "forgotten", utc(2026,12,5), reps=0)])
    row = out.progress[0]
    assert row.mastery_level == "forgotten" and row.reps == 0 and row.ever_known

def test_contract_duplicate_push_is_idempotent():
    w = seed_basic()
    item = _item(w.w_akarui, "known", utc(2026,12,5), reps=2, ever_known=True)
    first = _push(w, [item]); second = _push(w, [item])
    assert len(first.progress) == len(second.progress) == 1
    assert second.progress[0].reps == 2
