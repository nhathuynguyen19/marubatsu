"""Regression race né trần tạo từ tự tạo / scope trạng thái.

Cùng lớp bug race #943-#973 (16/12/2026), tồn dư audit đợt 4:
trần 5.000 từ tự tạo/user và 50 scope trạng thái/user kiểm đếm
trên bản chụp không khóa rồi mới insert. Hai lượt song song cùng
user tạo hai cặp/scope khác nhau khi đang ở mốc trần-1 đều thấy
chưa chạm trần nên cùng qua; gửi song song nhiều lượt thì vượt
trần tùy ý (scope checkpoint tới 128k ký tự phình DB). Sync push
custom/states cùng đường đếm không khóa nên cũng lọt.

Mô phỏng race không cần Postgres: khóa tạo theo user chèn dòng
người thắng (người thắng commit trong lúc lượt thua chờ khóa);
không khóa thì số đếm đọc được vẫn là bản chụp cũ dưới trần.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from app.models import CustomWord, UserStudyState
from app.services import study_state as state_svc
from app.services import sync as sync_svc
from app.services import words as words_svc
from app.services.errors import ValidationError
from app.services.sync import CustomWordPushItem, StatePushItem
from tests.world import USER1, World, run, seed_basic


def _arm_custom_winner(w, form="winner"):
    """Khóa tạo = chờ người thắng commit dòng custom của họ."""
    locks = []

    async def lock_create(user_id):
        locks.append(user_id)
        if len(locks) == 1:
            await w.custom_words.add(CustomWord(
                user_id=user_id, lesson_id=w.lesson_a1_l1.id,
                written_form=form, reading=form,
                meaning="nghĩa người thắng",
            ))

    w.custom_words.lock_create = lock_create
    return locks


def _arm_state_winner(w, scope="winner-scope"):
    locks = []

    async def lock_create(user_id):
        locks.append(user_id)
        if len(locks) == 1:
            await w.study_states.upsert(UserStudyState(
                user_id=user_id, scope_key=scope,
                sidebar_is_collapsed=False,
            ))

    w.study_states.lock_create = lock_create
    return locks


def _create(w, form):
    return run(w.words_svc.create_custom_word(
        user_id=USER1, lesson_id=w.lesson_a1_l1.id,
        written_form=form, reading=form, meaning="nghĩa giả",
    ))


def test_custom_quota_race_loser_rejected(monkeypatch):
    monkeypatch.setattr(words_svc, "MAX_CUSTOM_WORDS_PER_USER", 3)
    w = seed_basic()
    _create(w, "ああ")
    _create(w, "いい")
    locks = _arm_custom_winner(w)
    # Người thắng tạo dòng thứ 3 trong lúc lượt thua chờ khóa:
    # lượt thua phải chạm trần như đường tuần tự, không tạo dòng 4.
    with pytest.raises(ValidationError, match="giới hạn"):
        _create(w, "うう")
    rows = run(w.custom_words.list_by_user(
        USER1, limit=100, include_deleted=True))
    assert {r.written_form for r in rows} == {"ああ", "いい", "winner"}
    assert locks


def test_custom_quota_race_sync_loser_skipped(monkeypatch):
    monkeypatch.setattr(sync_svc, "MAX_CUSTOM_WORDS_PER_USER", 2)
    w = seed_basic()
    _create(w, "ああ")
    locks = _arm_custom_winner(w)
    run(w.sync.push(
        user_id=USER1, progress=[], states=[],
        custom_words=[CustomWordPushItem(
            client_id=uuid.uuid4(), lesson_id=w.lesson_a1_l1.id,
            written_form="うう", reading="うう", meaning="nghĩa giả",
        )],
        slim=True,
    ))
    rows = run(w.custom_words.list_by_user(
        USER1, limit=100, include_deleted=True))
    assert {r.written_form for r in rows} == {"ああ", "winner"}
    assert locks


def test_state_scope_quota_race_loser_rejected(monkeypatch):
    monkeypatch.setattr(state_svc, "MAX_STUDY_STATE_SCOPES_PER_USER", 3)
    w = World()
    uid = uuid.uuid4()
    run(w.study_state.save_state(uid, "study",
                                 sidebar_is_collapsed=True))
    run(w.study_state.save_state(uid, "grammar",
                                 sidebar_is_collapsed=True))
    locks = _arm_state_winner(w)
    with pytest.raises(ValidationError, match="giới hạn"):
        run(w.study_state.save_state(
            uid, "spam-scope", checkpoint={"x": "y" * 1000}))
    rows = run(w.study_states.list_by_user(uid, limit=100))
    assert {r.scope_key for r in rows} == {
        "study", "grammar", "winner-scope"}
    assert locks


def test_state_scope_quota_race_sync_loser_skipped(monkeypatch):
    monkeypatch.setattr(sync_svc, "MAX_STUDY_STATE_SCOPES_PER_USER", 2)
    w = World()
    uid = uuid.uuid4()
    run(w.study_state.save_state(uid, "study",
                                 sidebar_is_collapsed=True))
    locks = _arm_state_winner(w)
    run(w.sync.push(
        user_id=uid, progress=[],
        states=[StatePushItem(
            scope_key="spam-scope",
            updated_at=datetime.now(timezone.utc),
            checkpoint={"x": 1},
        )],
        slim=True,
    ))
    rows = run(w.study_states.list_by_user(uid, limit=100))
    assert {r.scope_key for r in rows} == {"study", "winner-scope"}
    assert locks
