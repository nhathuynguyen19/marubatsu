"""Cảnh báo mất điểm Ranking âm thầm (sự cố 13/12 #504).

Đúng trình tự lỗi cũ: chấm hàng đợi local (grade + client_event_id)
-> sync push gộp progress; nếu recorder thiếu ở wiring thì trước
đây điểm mất lặng. Nay phải log ERROR `ranking_alert ...` để giám
sát bắt được. Có recorder thì ghi điểm, không cảnh báo; sync
thường không đủ điều kiện cũng không cảnh báo.
"""

from __future__ import annotations

import logging

from app.services.sync import ProgressPushItem
from tests.world import USER1, run, seed_basic, utc


def _eligible(w, word, event_id):
    return ProgressPushItem(
        word_id=word.id, mastery_level="known",
        last_marked_at=utc(2026, 12, 13), reps=1, ever_known=True,
        grade="good", client_event_id=event_id,
    )


def test_sync_eligible_without_recorder_alerts(caplog):
    w = seed_basic()
    assert w.sync._ranking is None  # wiring thiếu như sự cố cũ
    item = _eligible(w, w.w_akarui, "evt-alert-1")
    with caplog.at_level(logging.ERROR, logger="marubatsu.sync"):
        run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    alerts = [r for r in caplog.records if "ranking_alert" in r.message]
    assert len(alerts) == 1
    assert "eligible=1" in alerts[0].message
    assert "recorder_missing=1" in alerts[0].message
    # Không lộ định danh vào log cảnh báo.
    assert str(USER1) not in alerts[0].message
    assert "evt-alert-1" not in alerts[0].message


def test_sync_eligible_with_recorder_no_alert(caplog):
    w = seed_basic()
    calls = []

    class StubRecorder:
        async def record_grade(self, **kw):
            calls.append(kw)
            return 10

    w.sync._ranking = StubRecorder()
    item = _eligible(w, w.w_akarui, "evt-alert-2")
    with caplog.at_level(logging.ERROR, logger="marubatsu.sync"):
        run(w.sync.push(user_id=USER1, progress=[item], states=[]))
    assert len(calls) == 1
    assert not [r for r in caplog.records if "ranking_alert" in r.message]


def test_sync_ineligible_without_recorder_no_alert(caplog):
    w = seed_basic()
    # Sync thường: không grade/client_event_id -> 0 điểm theo thiết
    # kế, không phải mất điểm, không cảnh báo.
    plain = ProgressPushItem(
        word_id=w.w_akarui.id, mastery_level="known",
        last_marked_at=utc(2026, 12, 13), reps=1, ever_known=True,
    )
    with caplog.at_level(logging.ERROR, logger="marubatsu.sync"):
        run(w.sync.push(user_id=USER1, progress=[plain], states=[]))
    assert not [r for r in caplog.records if "ranking_alert" in r.message]
