"""Kẹp kích thước checkpoint trạng thái học (SaveState/SyncPushState).

Checkpoint thật của frontend chỉ vài KB (khóa/bài/từ/vị trí, bài đã
chọn, deck mode/filter, session requeue, guide/minimal flags). Dict
khổng lồ phải 422 ở schema trước endpoint — đường PUT lưu trạng thái
không nằm trong payload guard 2MB của /sync + /feedback, nên không
kẹp thì payload đi thẳng xuống cột JSONB.
"""

import json
import uuid

import pytest
from pydantic import ValidationError

from app.schemas import SaveStateIn, SyncPushIn, SyncPushStateIn

NOW = "2026-12-15T00:00:00Z"
# Trần serialize rộng: checkpoint thật lớn nhất (500 bài đã chọn +
# session maps vài trăm từ) vẫn dưới xa mức này.
LIMIT = 131072


def _real_checkpoint():
    return {
        "course_id": str(uuid.uuid4()),
        "lesson_id": str(uuid.uuid4()),
        "word_id": str(uuid.uuid4()),
        "word_index": 12,
        "deck_order": None,
        "selected_lesson_ids": [str(uuid.uuid4()) for _ in range(108)],
        "deck_mode": "random",
        "mode": "random",
        "deck_filter": "due",
        "filter": "due",
        "queue_empty": False,
        "selected_word_count": 657,
        "queue_word_count": 379,
        "session_requeue_counts": {
            str(uuid.uuid4()): 2 for _ in range(300)
        },
        "session_review_rounds": {
            str(uuid.uuid4()): 1 for _ in range(300)
        },
        "session_pending_requeue": [str(uuid.uuid4()) for _ in range(100)],
        "study_tour_seen_at": NOW,
        "guide_seen": True,
        "minimal_mode": False,
    }


def test_real_checkpoint_still_accepted():
    cp = _real_checkpoint()
    assert len(json.dumps(cp)) < LIMIT
    assert SaveStateIn(checkpoint=cp).checkpoint == cp
    state = SyncPushStateIn(scope_key="study", checkpoint=cp, updated_at=NOW)
    assert state.checkpoint == cp
    assert SaveStateIn(checkpoint=None).checkpoint is None
    assert SaveStateIn().checkpoint is None


def test_oversized_checkpoint_rejected_before_endpoint():
    huge = {"blob": "x" * (LIMIT + 1)}
    with pytest.raises(ValidationError):
        SaveStateIn(checkpoint=huge)
    with pytest.raises(ValidationError):
        SyncPushStateIn(scope_key="study", checkpoint=huge, updated_at=NOW)
    with pytest.raises(ValidationError):
        SyncPushIn(
            states=[
                {
                    "scope_key": "study",
                    "checkpoint": huge,
                    "updated_at": NOW,
                }
            ]
        )


def test_nested_oversized_checkpoint_rejected():
    # Không chỉ chuỗi dài: lồng sâu/nhiều khóa nhỏ cộng lại quá trần
    # cũng phải chặn theo tổng kích thước serialize.
    nested = {f"k{i}": {"v": "x" * 200} for i in range(1000)}
    assert len(json.dumps(nested)) > LIMIT
    with pytest.raises(ValidationError):
        SaveStateIn(checkpoint=nested)
